# -*- coding: utf-8 -*-
"""Гипотеза «линковать тот же OpenBLAS = побитово тот же результат»: проверка ctypes.

Вопрос один: если Rust-ядро будет не воспроизводить порядок numpy, а ВЫЗЫВАТЬ ту же
библиотеку (DLL из numpy.libs, scipy-openblas 0.3.29), совпадут ли суммы бит в бит?

DLL numpy отдаёт наружу только ILP64/FORTRAN-имена (`scipy_cblas_ddot64_`, `scipy_ddot64_`,
`scipy_DDOT64_`), поэтому сначала подбираем рабочую сигнатуру вызова на контрольном примере,
затем сверяемся побитово с `np.dot` на ОКНАХ ВАЛИКА (снимки out/stroke_tail_dump.npz) и на
синтетике по всему диапазону длин.

    python -X utf8 probe_link_same_blas.py
"""

import os
# Временной каталог разработки: раньше здесь был жёстко прописан путь конкретной
# машины; теперь — система. (для воспроизведения замеров без личных путей)
import tempfile as _tf
_TEMP = os.path.join(_tf.gettempdir(), 'opencode')
import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
СПЫК = os.path.join(_TEMP, 'aibrush-venv\\Lib\\site-packages')
DLL = os.path.join(СПЫК, 'numpy.libs', 'libscipy_openblas64_-13e2df515630b4a41f92893938845698.dll')
V_P = ctypes.c_void_p
I32, I64, F64 = ctypes.c_int32, ctypes.c_int64, ctypes.c_double

# CBLAS-константы (стандартный cblas.h): CblasRowMajor=101, CblasNoTrans=101
К = dict((n, в) for n, в in (('rowmajor', 101), ('colmajor', 102), ('notrans', 101),
                             ('trans', 102), ('up', 121), ('lower', 122)))


P64 = ctypes.POINTER(F64)
PI64 = ctypes.POINTER(I64)
PI32 = ctypes.POINTER(I32)


def варианты(б):
    """Все сигнатуры вызова ddot, которые вообще может иметь этот DLL (ILP64/FORTRAN-имена).

    ВАЖНО: CDLL кэширует CFuncPtr по имени, а restype/argtypes — свойства ОДНОГО
    объекта, поэтому настройка ОБЯЗАНА быть в момент вызова (в зов), иначе последний
    построенный вариант затирает предыдущие для того же символа.
    """
    ОТВ = []

    def сделай(имя, н, у, стиль, возврат_по_ссылке, разворот=False, строк=False):
        f = getattr(б, имя)

        def зов(x, y, f=f, н=н, у=у, стиль=стиль, вв=возврат_по_ссылке,
                разворот=разворот, строк=строк):
            f.restype = н
            f.argtypes = у
            пх, пy = x.ctypes.data_as(V_P), y.ctypes.data_as(V_P)
            if стиль == 'cblas':
                н64, п1, в1, п2, в2 = (I64(x.size), пy, I64(1), пх, I64(1)) if разворот \
                    else (I64(x.size), пх, I64(1), пy, I64(1))
                if вв:
                    out = np.float64(0.0)
                    f(н64, п1, в1, п2, в2, ctypes.byref(out))
                    return float(out)
                return f(н64, п1, в1, п2, в2)
            if стиль == 'cblas32':                    # n/inc как int32 (вдруг LP64-имя)
                return f(I32(x.size), пх, I32(1), пy, I32(1))
            н64 = I64(x.size)
            н32 = I32(x.size)
            if стиль == 'f77ref64':                   # подпрограмма x/y/n64/ret
                out = np.float64(0.0)
                f(пх, пy, ctypes.byref(н64), ctypes.byref(out))
                return float(out)
            if стиль == 'f77ref32':                   # подпрограмма x/y/n32/ret
                out = np.float64(0.0)
                f(пх, пy, ctypes.byref(н32), ctypes.byref(out))
                return float(out)
            if стиль == 'f77fn64':                    # функция double(x,y,n64*)
                return f(пх, пy, ctypes.byref(н64))
            if стиль == 'f77fn32':                    # функция double(x,y,n32*)
                return f(пх, пy, ctypes.byref(н32))
            if стиль == 'f77fn64ret':                 # функция + скрытый ret-указатель
                out = np.float64(0.0)
                return f(пх, пy, ctypes.byref(н64), ctypes.byref(out))
            if стиль == 'f77fn64str':                 # ...+ длина скрытой строки (legacy)
                return f(пх, пy, ctypes.byref(н64), ctypes.c_size_t(0))
            raise ValueError(стиль)
        return зов

    for имя in ('scipy_cblas_ddot64_', 'scipy_ddot64_', 'scipy_DDOT64_', 'scipy_ddot_64_'):
        if getattr(б, имя, None) is None:
            continue
        if имя.startswith('scipy_cblas'):
            набор = [
                ('cblas', F64, [I64, V_P, I64, V_P, I64], False, False, False,
                 'double n64/x/incx64/y/incy64'),
                ('cblas', F64, [I64, V_P, I32, V_P, I32], False, False, False,
                 'double n64/x/incx32/y/incy32'),
                ('cblas32', F64, [I32, V_P, I32, V_P, I32], False, False, False,
                 'double n32/x/incx32/y/incy32'),
                ('cblas', F64, [I64, V_P, I64, V_P, I64], False, True, False,
                 'double n64/y/incy64/x/incx64 (разворот)'),
                ('cblas', None, [I64, V_P, I64, V_P, I64], True, False, False,
                 'subroutine n64/x/incx64/y/incy64/ret'),
            ]
        else:
            набор = [
                ('f77fn64', F64, [V_P, V_P, PI64], True, False, False, 'double x/y/n64*'),
                ('f77fn32', F64, [V_P, V_P, PI32], True, False, False, 'double x/y/n32*'),
                ('f77ref64', None, [V_P, V_P, PI64, P64], False, False, False,
                 'subroutine x/y/n64*/ret*'),
                ('f77ref32', None, [V_P, V_P, PI32, P64], False, False, False,
                 'subroutine x/y/n32*/ret*'),
                ('f77fn64ret', F64, [V_P, V_P, PI64, P64], True, False, False,
                 'double x/y/n64*/скрытый-ret*'),
                ('f77fn64str', F64, [V_P, V_P, PI64, ctypes.c_size_t], True, False, False,
                 'double x/y/n64*/len'),
            ]
        for стиль, н, у, вв, разворот, строк, метка in набор:
            ОТВ.append(('%s · %s' % (имя, метка),
                        сделай(имя, н, у, стиль, вв, разворот, строк)))
    return ОТВ


def контрольный(зов, rng):
    """Есть ли хоть намёк на правильную подписку: совпадает ли с np.dot хотя бы приблизительно."""
    for n in (5, 32):
        x = rng.random(n)
        y = rng.random(n)
        try:
            а = зов(np.ascontiguousarray(x), np.ascontiguousarray(y))
            if а is None or not isinstance(а, (int, float)):
                return False
            а = float(а)
        except Exception:
            return False
        if not np.isfinite(а) or abs(а - float(np.dot(x, y))) > 1e-9 * (1 + abs(float(np.dot(x, y)))):
            return False
    return True


def окна_из_снимков(путь_npz, предел=4000):
    """Окна свёртки из снятых вызовов `_валик_бока`: (кусок данных, ядро) как их видит DOUBLE_dot."""
    д = np.load(путь_npz)
    пары = []
    i = 0
    while 'в.D_%d' % i in д:
        D = np.ascontiguousarray(д['в.D_%d' % i], np.float64).ravel()
        for шаблон in ('в.расп_%d', 'в.p_%d'):
            v = np.ascontiguousarray(д[шаблон % i], np.float64).ravel()
            if 2 <= v.size <= 200 and D.size >= v.size:
                шаг = max(1, (D.size - v.size) // 7 or 1)
                for start in range(0, D.size - v.size + 1, шаг):
                    пары.append((D[start:start + v.size].copy(), v.copy()))
                    if len(пары) >= предел:
                        return пары
        i += 1
    return пары


_u = ctypes.CDLL('ucrtbase')
_u.fma.restype = F64
_u.fma.argtypes = [F64] * 3


def модель_ddot(x, y):
    """Порядок OpenBLAS 0.3.29 Haswell ddot (probe_ddot_model.py): 16-элементные
    FMA-блоки 4 накопителя × 4 lanes, дерево T/U/V/W, хвост mul+add без FMA."""
    n = x.size
    m = n // 16
    if m:
        acc = [0.0] * 16
        for b in range(m):
            base = 16 * b
            for k in range(4):
                for j in range(4):
                    i = base + 4 * k + j
                    acc[4 * k + j] = _u.fma(x[i], y[i], acc[4 * k + j])
        T0 = (acc[0] + acc[2], acc[1] + acc[3])
        T1 = (acc[4] + acc[6], acc[5] + acc[7])
        T2 = (acc[8] + acc[10], acc[9] + acc[11])
        T3 = (acc[12] + acc[14], acc[13] + acc[15])
        U = (T0[0] + T1[0], T0[1] + T1[1])
        V = (T2[0] + T3[0], T2[1] + T3[1])
        W = (U[0] + V[0], U[1] + V[1])
        d = W[0] + W[1]
    else:
        d = 0.0
    for i in range(16 * m, n):
        d = d + float(y[i]) * float(x[i])
    return d


def поподписи(арг):
    """Вызвать ОДНУ подпись в этом процессе (для запуска из-под субпроцесса: неверная
    подпись роняет процесс кодом 0xC0000005, поэтому каждая проверяется отдельно)."""
    б = ctypes.CDLL(DLL)
    список = варианты(б)
    имя, зов = список[арг]
    rng = np.random.default_rng(0)
    if not контрольный(зов, rng):
        print('%s|нет' % имя)
        return
    пары = окна_из_снимков(os.path.join(ЗДЕСЬ, 'out', 'stroke_tail_dump.npz'))
    расх = [x.size for x, y in пары
            if np.float64(зов(x, y)).view(np.uint64) != np.float64(float(np.dot(x, y))).view(np.uint64)]
    плохие = []
    for n in range(1, 97):
        for масштаб in (1e-8, 1.0, 1e8):
            x = rng.random(n) * масштаб
            y = rng.random(n) * масштаб
            if np.float64(зов(np.ascontiguousarray(x), np.ascontiguousarray(y))).view(np.uint64) \
                    != np.float64(float(np.dot(x, y))).view(np.uint64):
                плохие.append(n)
    # сравнение с МОДЕЛЬЮ порядка (probe_ddot_model) на тех же данных
    расх_м = 0
    пробы_м = 0
    for x, y in пары[:1500]:
        пробы_м += 1
        if np.float64(зов(x, y)).view(np.uint64) != np.float64(модель_ddot(x, y)).view(np.uint64):
            расх_м += 1
    for n in range(1, 97):
        x = rng.random(n)
        y = rng.random(n)
        пробы_м += 1
        if np.float64(зов(np.ascontiguousarray(x), np.ascontiguousarray(y))).view(np.uint64) \
                != np.float64(модель_ddot(x, y)).view(np.uint64):
            расх_м += 1
    print('%s|окно=%d|расхождений=%d|длины=%s|синтетика=%s|модель=%d/%d'
          % (имя, len(пары), len(расх), sorted(set(расх))[:8], sorted(set(плохие))[:14],
             расх_м, пробы_м))


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == '--только':
        поподписи(int(sys.argv[2]))
        sys.exit(0)

    print('DLL:', DLL, '· есть' if os.path.exists(DLL) else '· НЕТ')
    if not os.path.exists(DLL):
        sys.exit(1)
    б = ctypes.CDLL(DLL)
    if hasattr(б, 'openblas_get_config64_'):
        f = getattr(б, 'openblas_get_config64_')
        f.restype = ctypes.c_char_p
        print('конфиг OpenBLAS:', (f() or b'?').decode('ascii', 'replace')[:140])

    import subprocess
    print('\nподбор сигнатуры (каждая — в своём процессе, неверная = access violation):')
    живые = []
    for номер, (имя, _) in enumerate(варианты(б)):
        р = subprocess.run([sys.executable, '-X', 'utf8', os.path.abspath(__file__), '--только',
                            str(номер)], capture_output=True, text=True, cwd=ЗДЕСЬ)
        отклик = (р.stdout or '').strip().splitlines()
        строка = отклик[-1] if отклик else 'крах (%s)' % hex(р.returncode & 0xffffffff)
        print('  %-62s %s' % (имя, 'подходит' if '|расхождений' in строка else
                              ('не подходит' if строка.endswith('нет') else строка)))
        if '|расхождений' in строка:
            живые.append(строка)
    print('\nитог по рабочим подписям:')
    for с in живые:
        print('  ', с)
