# -*- coding: utf-8 -*-
"""GPU-ветка плотных стадий (G2/STOP-2): клиент однопроцессного GPU-агента.

Зачем отдельный процесс-агент (решение архитектуры «один владелец контекста»):
  * cupy живёт в g1venv (вне venv боёвки — правило задачи), а CUDA-контекст на WDDM
    обязан иметь ОДНОГО владельца: 14 процессов-полос со своими контекстами сериализуются
    драйвером и деградируют (замер G1); агент — единственный, кто трогает 5090;
  * venv боёвки остаётся без тяжёлых зависимостей: KIST_GPU=0 — путь вообще без этого
    файла (native дёргает gpu только при включённом флаге).

Транспорт: Windows shared memory (ольный буфер-кольцо) + TCP-loopback как «дверной
звонок»; агент регистрирует shm как pinned (cudaHostRegister) — H2D/D2H нулевой копии.
Сервер сериализует запросы (одна GPU-очередь). Любая ошибка клиента/агента — исключение,
вызывающий обязан откатиться на CPU-путь; после 3 подряд неудач клиент выключается.

Запуск агента клиентом: python.exe из G1VENV (env KIST_GPU_PY) детачем,
скрипт out\\_g2_gpu\\g2_gpu_agent.py; порт фиксированный, повторное подключение переиспользуется.
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time

ВКЛ = os.environ.get('KIST_GPU', '0') == '1'
ПОРТ = int(os.environ.get('KIST_GPU_PORT', '47823'))
МИН_ПИКС = int(os.environ.get('KIST_GPU_MIN_PX', '25000'))
ЗАПАС_СЕК = 30.0

_ЗАМОК = threading.RLock()   # реентерабелен: _сбой вызывается из-под ровнять
_СОК = None          # активное соединение с агентом
_ШМ = None           # multiprocessing.shared_memory.SharedMemory
_СБОИ = 0
_ОТКЛЮЧЁН = False

# диагностика (KIST_GPU_STATS=каталог): в конце процесса пишем json с фактом работы
_СТАТ = dict(зов=0, гпу=0, мелко=0, откат=0, ждём=0.0, пикс=0)
_ФАЙЛ_СТАТ = os.environ.get('KIST_GPU_STATS')
if _ФАЙЛ_СТАТ and ВКЛ:
    import atexit

    def _дамп_стат():
        try:
            os.makedirs(_ФАЙЛ_СТАТ, exist_ok=True)
            вр = os.path.join(_ФАЙЛ_СТАТ, 'pid%d.json.вр' % os.getpid())
            with open(вр, 'w', encoding='utf-8') as f:
                json.dump(_СТАТ, f, ensure_ascii=False)
            os.replace(вр, os.path.join(_ФАЙЛ_СТАТ, 'pid%d.json' % os.getpid()))
        except OSError:
            pass

    atexit.register(_дамп_стат)
    _ДАМП_КАЖДЫХ = 200          # полосы убиваются без atexit — шим пер пишет каждые N зовов

# раскладка буфера (Б): вход f32 затем выход f32; смещения считает клиент и агент одинаково
_ПОЛЯ_ВХОД = ('V', 'цвет', 'рядом', 'ц_рядом', 'трогает', 'след')


def _агент_команда():
    пайтон = os.environ.get('KIST_GPU_PY')   # venv GPU-ветки (cupy), задаётся извне
    if not пайтон:
        raise RuntimeError('KIST_GPU_PY: не указан python GPU-ветки (cupy)')
    здесь = os.path.dirname(os.path.abspath(__file__))
    скрипт = os.path.join(здесь, 'out', '_g2_gpu', 'g2_gpu_agent.py')
    return [пайтон, '-X', 'utf8', скрипт]


def _подключиться(ожидать=0.0):
    """Открыть соединение с агентом; вернуть True. Бросает gaierror/refused, если агента нет."""
    global _СОК, _ШМ
    к = time.time() + ожидать
    while True:
        try:
            s = socket.create_connection(('127.0.0.1', ПОРТ), timeout=120)
            break
        except OSError:
            if time.time() >= к:
                raise
            time.sleep(0.25)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    h = _readline(s)
    from multiprocessing import shared_memory
    шм = shared_memory.SharedMemory(name=h['shm'])
    _СОК, _ШМ = s, шм
    return True


def _readline(s):
    б = b''
    while not б.endswith(b'\n'):
        ч = s.recv(4096)
        if not ч:
            raise ConnectionError('агент закрыл соединение')
        б += ч
    return json.loads(б.decode('utf-8'))


def _writeline(s, д):
    s.sendall(json.dumps(д, ensure_ascii=False).encode('utf-8') + b'\n')


def _раскладка(ф) -> int:
    """Общий размер буфера под поля dict форм; смещения — то же вычисление у агента."""
    с = 0
    for и in _ПОЛЯ_ВХОД + ('v2', 'ушло', 'цвет2'):
        н = ф.get(и)
        с += (0 if н is None else int(н)) * 4
    return с


def _смещения(ф):
    с, вы = 0, {}
    for и in _ПОЛЯ_ВХОД + ('v2', 'ушло', 'цвет2'):
        н = ф.get(и)
        вы[и] = (с, н)
        с += (0 if н is None else int(н)) * 4
    return вы


def _поднять_агента():
    """Эксклюзивный лок-файл: победитель спавнит агента, остальные ждут порт."""
    лок = os.path.join(tempfile.gettempdir(), 'kist_gpu_agent.lock')
    победитель = False
    try:
        fd = os.open(лок, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        победитель = True
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
    except FileExistsError:
        try:
            if time.time() - os.path.getmtime(лок) > 120:      # висяк прошлого спавна
                os.remove(лок)
                return _поднять_агента()
        except OSError:
            pass
    if победитель:
        try:
            devnull = subprocess.DEVNULL
            subprocess.Popen(_агент_команда(), stdin=devnull, stdout=devnull,
                             stderr=devnull,
                             creationflags=0x00000008 | 0x00000200,  # DETACHED | NEW_GROUP
                             close_fds=True)
        finally:
            def _снять():
                try:
                    os.remove(лок)
                except OSError:
                    pass
            threading.Timer(10.0, _снять).start()
    _подключиться(ожидать=ЗАПАС_СЕК)


def доступен():
    глобальные = globals()
    if not ВКЛ or глобальные['_ОТКЛЮЧЁН']:
        return False
    if _СОК is not None:
        return True
    try:
        try:
            _подключиться(ожидать=0.0)
        except OSError:
            _поднять_агента()
        return True
    except Exception:
        глобальные['_СБОИ'] = глобальные['_СБОИ'] + 1
        if глобальные['_СБОИ'] >= 3:
            глобальные['_ОТКЛЮЧЁН'] = True
        return False


def _сбой(е):
    global _СОК, _ШМ, _СБОИ, _ОТКЛЮЧЁН
    with _ЗАМОК:
        for о in (_СОК, _ШМ):
            try:
                if о is not None:
                    о.close()
            except Exception:
                pass
        _СОК, _ШМ = None, None
        _СБОИ += 1
        if _СБОИ >= 3:
            _ОТКЛЮЧЁН = True
    raise е


def ровнять(V, цвет, W, доля, тау, рядом, ц_рядом, трогает, след):
    """`укладка._ровнять` на 5090 (f32). Возвращает (V2, ушло, цвет2) — f64-копии;
    цвет2 — обновлённый цвет (дыра/шов ветки). Ошибки — на совести вызывающего (CPU-откат)."""
    import numpy as нп
    _СТАТ['зов'] += 1
    по = {'V': V.size, 'цвет': цвет.size}
    if рядом is not None:
        по['рядом'] = рядом.size
    if ц_рядом is not None:
        по['ц_рядом'] = ц_рядом.size
    if трогает is not None:
        по['трогает'] = трогает.size
    if след is not None:
        по['след'] = след.size
    по['v2'] = V.size
    по['ушло'] = V.size                       # отдаём всегда; ушло=None решает агент (флаг)
    по['цвет2'] = цвет.size
    if V.size < МИН_ПИКС:
        # мелкое окно (лист 700, дальние мазки): латентность агента съедает выигрыш —
        # кроссовер по замеру g2_кроссовер.txt ~25k px; остаёмся на CPU-ядре
        _СТАТ['мелко'] += 1
        raise ValueError('окно %d px < порога %d' % (V.size, МИН_ПИКС))
    см = _смещения(по)
    с_полный = _раскладка(по)
    with _ЗАМОК:
        if _ШМ.size < с_полный:
            raise ValueError('shm мал: %d < %d' % (_ШМ.size, с_полный))
        буф = _ШМ.buf
        т0 = time.perf_counter()
        try:
            for и, а in (('V', V), ('цвет', цвет), ('рядом', рядом), ('ц_рядом', ц_рядом),
                         ('трогает', трогает), ('след', след)):
                о, н = см[и]
                if а is None:
                    continue
                х = а if (а.dtype == нп.float32 and а.flags['C_CONTIGUOUS']) \
                    else нп.ascontiguousarray(а, нп.float32)
                в = нп.frombuffer(буф, dtype=нп.float32, count=н, offset=о)
                в[:] = х.ravel()
            _writeline(_СОК, {'op': 'ровнять', 'h': int(V.shape[0]), 'w': int(V.shape[1]),
                              'смещения': {к: [о, н] for к, (о, н) in см.items()},
                              'скаляры': [float(W), float(доля), float(тау)]})
            р = _readline(_СОК)
            if not р.get('ok'):
                raise RuntimeError('агент: %s' % р.get('ошибка', '?'))
            нв = р.get('нет_ушло')
            от = {}
            for и, форма in (('v2', V.shape), ('ушло', V.shape), ('цвет2', цвет.shape)):
                о, н = см[и]
                от[и] = нп.frombuffer(буф, dtype=нп.float32, count=н,
                                      offset=о).reshape(форма)
            v2 = нп.array(от['v2'], dtype=нп.float64)
            ушло = None if нв else нп.array(от['ушло'], dtype=нп.float64)
            цвет2 = нп.array(от['цвет2'], dtype=нп.float64)
            _СТАТ['гпу'] += 1
            _СТАТ['пикс'] += int(V.size)
            _СТАТ['ждём'] += time.perf_counter() - т0
            if _ФАЙЛ_СТАТ and _СТАТ['гпу'] % _ДАМП_КАЖДЫХ == 0:
                _дамп_стат()
            return v2, ушло, цвет2
        except Exception as е:
            _СТАТ['откат'] += 1
            _сбой(е)
