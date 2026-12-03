# -*- coding: utf-8 -*-
"""G2/STOP-2: GPU-агент — единственный владелец CUDA-контекста (5090) для боёвки.

Клиент — разработка/gpu.py (KIST_GPU=1). Транспорт: shared memory (pinned через
cudaHostRegister) + TCP-loopback «дверной звонок»; запросы сериализованы замком
(одна GPU-очередь, как в модели STOP-1).

Что считает: `укладка._ровнять` ТЕМ ЖЕ кодом движка, но namespace-нимбом numpy→cupy
(f32). Побитовость не требуется (вердикт ХОД_СКОРОСТЬ2: «глаза + SSIM»), семантика —
дословно та же функция, поэтому расхождение = разнице f32/f64 (~1e-5..1e-6).

Запуск (обычно детачем от клиента):
  set G1_TARGET=5090
  g1venv\\python.exe -X utf8 g2_gpu_agent.py
"""
import ctypes
import json
import os
import socket
import socketserver
import sys
import threading

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
РАЗР = os.path.abspath(os.path.join(ЗДЕСЬ, '..', '..'))
КОРЕНЬ = os.path.abspath(os.path.join(РАЗР, '..'))
os.environ.setdefault('G1_TARGET', '5090')
sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), '_g1_gpu'))  # g1_dev
sys.path.insert(0, ЗДЕСЬ)
sys.path.insert(0, os.path.join(КОРЕНЬ, 'движок'))
sys.path.insert(0, os.path.join(РАЗР, 'windll_patch'))

from g1_dev import pin_target, target_bus                    # noqa: E402
pin_target()                                                 # CVD + nvrtc DLL-директории
# pip-разданные CUDA DLL (cublas/cusolver/…): cupy грузит их по имени — каталоги bin
# надо объявить так же, как g1_dev делает для nvrtc
import glob                                                      # noqa: E402
for бин in sorted(glob.glob(r'C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12*\bin'),
                  reverse=True):        # cupy 13.6 собран под CUDA 12: cublas64_12.dll
    if os.path.isdir(бин):
        os.add_dll_directory(бин)
        if бин not in os.environ.get('PATH', ''):
            os.environ['PATH'] = бин + os.pathsep + os.environ['PATH']
import site                                                   # noqa: E402
for корень in list(site.getsitepackages()) + [os.path.join(sys.prefix, 'Lib', 'site-packages')]:
    нв = os.path.join(корень, 'nvidia')
    if not os.path.isdir(нв):
        continue
    for имяв in os.listdir(нв):
        бин = os.path.join(нв, имяв, 'bin')
        if os.path.isdir(бин):
            os.add_dll_directory(бин)
            if бин not in os.environ.get('PATH', ''):
                os.environ['PATH'] = бин + os.pathsep + os.environ['PATH']
import numpy as np_                                          # noqa: E402
import cupy as cp                                            # noqa: E402

props = cp.cuda.runtime.getDeviceProperties(0)
assert props['pciBusID'] == target_bus() == 1, 'агент сел не на 5090'
print('агент: device', props['name'].decode(), flush=True)

ПОРТ = int(os.environ.get('KIST_GPU_PORT', '47823'))
ШМ_ИМЯ = 'kistgpu_g2_ring'
ШМ_РАЗМЕР = 320 << 20                                        # 320 МБ

# --------------------------------------------------------------------- numpy→cupy ним
def _accum(уф, знак):
    """ufunc.accumulate (prefix max/min) для cupy: log-шаговое удвоение сдвигов."""
    def акк(a, axis=-1):
        a = cp.asarray(a)
        if a.ndim != 2 or axis not in (0, 1, -1):
            raise NotImplementedError('accumulate: только 2D')
        ос = 1 if axis in (1, -1) else 0
        # sentinel в dtype массива, чтобы не было upcast'а
        сдв = abs(int(a.max())) + a.shape[ос] + 8
        заполн = -сдв if знак > 0 else сдв
        out = a
        шаг = 1
        while шаг < a.shape[ос]:
            сдвигнутый = cp.full(out.shape, заполн, out.dtype)
            if ос == 1:
                сдвигнутый[:, шаг:] = out[:, :-шаг]
            else:
                сдвигнутый[шаг:, :] = out[:-шаг, :]
            out = уф(out, сдвигнутый)
            шаг *= 2
        return out
    return акк


class _Прокси:
    """ufunc cupy + .accumulate (которого в cupy нет)."""
    def __init__(self, уф, знак):
        self._уф, self._акк = уф, _accum(уф, знак)

    def __call__(self, *а, **к):
        return self._уф(*а, **к)

    def __getattr__(self, и):
        if и == 'accumulate':
            return self._акк
        return getattr(self._уф, и)


class _Шим:
    """Атрибуты cupy; zeros/empty/full/ones по умолчанию — float32 (не float64);
    maximum/minimum с accumulate. numpy-функции, вызванные на cupy-массивах, и так
    делегируют в cupy — ним нужен только для СОЗДАНИЯ массивов внутри кода движка."""
    def __init__(self):
        self._дефолт = cp.float32

    def __getattr__(self, имя):
        if имя in ('zeros', 'empty', 'ones'):
            ф = getattr(cp, имя)

            def оборотка(*а, **к):
                к.setdefault('dtype', self._дефолт)
                return ф(*а, **к)
            return оборотка
        if имя == 'full':
            def ф(shape, fill, dtype=None, **к):
                return cp.full(shape, fill, dtype if dtype is not None else self._дефолт, **к)
            return ф
        if имя == 'maximum':
            return _Прокси(cp.maximum, +1)
        if имя == 'minimum':
            return _Прокси(cp.minimum, -1)
        return getattr(cp, имя)


шим = _Шим()

import кисть.укладка as У                                     # noqa: E402
import кисть.быстро as БЫ                                     # noqa: E402
import кисть.краска as КР                                     # noqa: E402
У.np = шим
БЫ.np = шим


def cp_в_кс(rgb):
    """`краска.в_кс` на cupy f32 (константы — те же массивы модуля, приведены к f32).
    Без `@`/matmul: cublas64_12.dll на машине нет — эквивалент через broadcast-сумму."""
    r = cp.clip(cp.asarray(rgb), 0.0, 1.0)
    база = cp.asarray(КР.БАЗИС, cp.float32)                      # (12, 3)
    r = КР._ПОЛ + (КР._ПОТОЛОК - КР._ПОЛ) * (r[..., None, :] * база[None, ...]).sum(-1)
    s = r + КР._РАССЕЯНИЕ0
    k = (1.0 - r) ** 2 / (2.0 * r) * s
    return cp.concatenate([k, s], axis=-1).astype(cp.float32)


def cp_из_кс(кс):
    кс = cp.asarray(кс)
    q = cp.maximum(кс[..., :КР.ПОЛОС], 0.0) / cp.maximum(кс[..., КР.ПОЛОС:], 1e-9)
    r = 1.0 + q - cp.sqrt(q * q + 2.0 * q)
    x = (r - КР._ПОЛ) / (КР._ПОТОЛОК - КР._ПОЛ)
    обр = cp.asarray(КР.ОБРАТНО, cp.float32)                     # (3, 12)
    rgb = (x[..., None, :] * обр[None, ...]).sum(-1)
    return cp.clip(rgb, 0.0, 1.0)


У.в_кс, У.из_кс = cp_в_кс, cp_из_кс


# ------------------------------------------------------------------ f32-форк стадии
# Копии `укладка._ровнять`/`укладка._сравнять_шов` дословно (движок кисть/укладка.py,
# строки 365–443), с ОДНИМ классом отличий: места, где numpy/cupy из-за weak promotion
# (bool*1.0, cupy 0-d / python float) апкастят f32 в f64, заменены на явный
# `.astype(np.float32)` — ЗНАЧЕНИЯ те же (bool·1.0 == float(bool)), скорость f32.
# Хелперы (_мениск/_дыры/_шов/_рамка/_коробка/_коробка_цвет/_круг) — общие с движком.
np = шим   # под этим именем форки видят cupy-ним (как в движке видят numpy)


def _ровнять_gpu(V, цвет, W, доля, тау, рядом=None, ц_рядом=None, трогает=None,
                 след=None, краски=None):
    r = max(2, int(round(У.Ч._РОВНО * W)))
    своя = V > 0.69 * тау
    n = max(2, int(round(У.Ч._РОВНО_ЩЕЛЬ * W)))
    есть = У._мениск(своя, 0.5 * n)
    дыры = У._дыры(есть, max(У.Ч._РОВНО * W, У.Ч._МЕНИСК[1]))
    if дыры is not None:
        есть |= дыры
    чужая = (((рядом > 0.69 * тау) & (след > 0.5))
             if рядом is not None and след is not None else None)
    щель = (У._шов(своя, чужая, трогает > У.Ч._МЕНИСК[2], след > У.Ч._МЕНИСК[2], W)
            if чужая is not None and чужая.any() else None)
    if щель is not None:
        есть = есть | щель
        n = max(n, int(np.ceil(max(У.Ч._МЕНИСК[0] * W, У.Ч._МЕНИСК[1]))))
    есть = есть.astype(np.float32)                      # f32: вместо `есть * 1.0`

    def трижды(a):
        return У._коробка(У._коробка(У._коробка(a, r), r), r)
    вес = np.maximum(трижды(есть), 1e-6)
    V2 = V + (трижды(V * есть) / вес - V) * есть * доля
    множитель = ((V * есть).sum() / max((V2 * есть).sum(), 1e-12)).astype(np.float32)
    V2 = np.where(есть > 0.0, V2 * множитель, V)
    ушло = None
    if щель is not None:
        V2, ушло = _сравнять_шов_gpu(V2, есть, щель, рядом, чужая, r, W, доля)
    if есть.any():
        rц = max(r, int(round(У.Ч._РОВНО_ТОН * W)))
        рм = У._рамка(есть > 0.0, rц)
        где, вес_ц, цв = есть[рм] > 0.0, (V * есть)[рм], цвет[рм]
        кс = np.zeros((2 * У.ПОЛОС,) + где.shape)
        кс[:, где] = (cp_в_кс(цв[где]) * вес_ц[где][:, None]).T
        ц = cp_из_кс(У._коробка_цвет(У._коробка_цвет(кс, rц), rц)[:, где].T
                     / np.maximum(У._коробка(У._коробка(вес_ц, rц), rц)[где], 1e-9)[:, None])
        осталось = (V[рм][где] * (1.0 - доля))[:, None]
        пришло = np.maximum(V2[рм][где][:, None] - осталось, 0.0)
        цв[где] = (цв[где] * осталось + ц * пришло) / np.maximum(осталось + пришло, 1e-12)
        if щель is not None:
            ш = У._рамка(щель, n)
            щ, в_с, в_ч, цв = щель[ш], V2[ш] * своя[ш], рядом[ш] * чужая[ш], цвет[ш]
            м_с, м_ч = У._коробка(в_с, n)[щ][:, None], У._коробка(в_ч, n)[щ][:, None]
            ц_с = У._коробка_цвет(np.moveaxis(цв * в_с[..., None], -1, 0), n)[:, щ].T \
                / np.maximum(м_с, 1e-9)
            ц_ч = У._коробка_цвет(np.moveaxis(ц_рядом[ш] * в_ч[..., None], -1, 0), n)[:, щ].T \
                / np.maximum(м_ч, 1e-9)
            цв[щ] = cp_из_кс((cp_в_кс(ц_с) * м_с + cp_в_кс(ц_ч) * м_ч)
                             / np.maximum(м_с + м_ч, 1e-9))
    return V2, ушло


def _сравнять_шов_gpu(V2, есть, щель, рядом, чужая, r, W, доля):
    rш = max(r, int(np.ceil(2.0 * max(У.Ч._МЕНИСК[0] * W, У.Ч._МЕНИСК[1]))))
    ш = У._рамка(щель, 6 * rш)
    е, V = есть[ш] > 0.0, V2[ш]
    ч = чужая[ш] & ~е

    def трижды(a):
        return У._коробка(У._коробка(У._коробка(a, rш), rш), rш)
    rк = max(1, rш // 2)
    сила = У._коробка(У._коробка(У._коробка(
        У._круг(щель[ш], 1.5 * rш).astype(np.float32), rк), rк), rк) * (е | ч)
    U = np.where(е, V, рядом[ш] * ч)
    Uн = U + (трижды(U) / np.maximum(
        трижды((е | ч).astype(np.float32)), 1e-6) - U) * сила * доля
    Uн = Uн - сила * U * ((Uн.sum() - U.sum())
                          / max((сила * U).sum(), 1e-12)).astype(np.float32)
    Uн = np.maximum(Uн, 0.0)
    V2 = V2.copy()
    V2[ш] = np.where(е, Uн, V)
    ушло = np.zeros(V2.shape)
    ушло[ш] = np.where(ч, U - Uн, 0.0)
    return V2, ушло

# --------------------------------------------------------------------- shm + pinned
from multiprocessing import shared_memory                     # noqa: E402
try:
    сирота = shared_memory.SharedMemory(name=ШМ_ИМЯ)
    сирота.close()
    сирота.unlink()
    сирота._buf = None
    del сирота
except FileNotFoundError:
    pass
шм = shared_memory.SharedMemory(create=True, size=ШМ_РАЗМЕР, name=ШМ_ИМЯ)
адрес = ctypes.addressof(ctypes.c_char.from_buffer(шм.buf))
cp.cuda.runtime.hostRegister(адрес, ШМ_РАЗМЕР, 0)             # H2D/D2H без лишней копии
print('агент: shm %s %d МБ registered' % (ШМ_ИМЯ, ШМ_РАЗМЕР >> 20), flush=True)

ЗАМОК = threading.Lock()


def _readline(s):
    б = b''
    while not б.endswith(b'\n'):
        ч = s.recv(4096)
        if not ч:
            return None
        б += ч
    return json.loads(б.decode('utf-8'))


def _writeline(s, д):
    s.sendall(json.dumps(д, ensure_ascii=False).encode('utf-8') + b'\n')


def _хост(см, н):
    о, к = см
    return np_.frombuffer(шм.buf, dtype=np_.float32, count=int(к), offset=int(о))


class Обработчик(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            _writeline(self.connection, {'shm': ШМ_ИМЯ, 'размер': ШМ_РАЗМЕР})
        except Exception:
            return
        while True:
            try:
                з = _readline(self.connection)
            except Exception:
                return
            if з is None:
                return
            try:
                with ЗАМОК:                                   # одна GPU-очередь
                    ответ = self.ровнять(з)
            except Exception as е:
                import traceback
                traceback.print_exc()
                ответ = {'ok': False, 'ошибка': repr(е)}
            try:
                _writeline(self.connection, ответ)
            except Exception:
                return

    @staticmethod
    def ровнять(з):
        см, ск = з['смещения'], з['скаляры']
        h, w = з['h'], з['w']

        def вход(имя, форма):
            о, к = см[имя]
            if not к:
                return None
            return cp.asarray(_хост(см[имя], к).reshape(форма))

        V = вход('V', (h, w))
        цвет = вход('цвет', (h, w, 3))
        рядом = вход('рядом', (h, w))
        ц_рядом = вход('ц_рядом', (h, w, 3))
        трогает = вход('трогает', (h, w))
        след = вход('след', (h, w))
        W, доля, тау = ск
        V2, ушло = _ровнять_gpu(V, цвет, W, доля, тау, рядом=рядом,
                                ц_рядом=ц_рядом, трогает=трогает, след=след)
        V2.get(out=_хост(см['v2'], V2.size).reshape((h, w)))
        if ушло is None:
            np_.frombuffer(шм.buf, dtype=np_.float32, count=V.size,
                           offset=int(см['ушло'][0]))[:] = 0.0
        else:
            ушло.get(out=_хост(см['ушло'], ушло.size).reshape((h, w)))
        цвет.get(out=_хост(см['цвет2'], цвет.size).reshape((h, w, 3)))
        return {'ok': True, 'нет_ушло': ушло is None}


class Сервер(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == '__main__':
    with Сервер(('127.0.0.1', ПОРТ), Обработчик) as с:
        print('агент: слушаю 127.0.0.1:%d' % ПОРТ, flush=True)
        try:
            с.serve_forever()
        finally:
            try:
                cp.cuda.runtime.hostUnregister(адрес)
            except Exception:
                pass
            шм.close()
            try:
                шм.unlink()
            except Exception:
                pass
