# -*- coding: utf-8 -*-
"""Финальная проверка модели ddot (OpenBLAS 0.3.29 Haswell) на прямых вызовах:
n<16: последовательно mul+add; n>=16: 4 накопителя × 4 lanes FMA по 16-блокам,
свёртка T_k[l]=A_k[l]+A_k[l+2]; U=T0+T1; V=T2+T3; W=U+V; d=W0+W1;
хвост n1..n-1: mul+add (без FMA)."""

import os
# Временной каталог разработки: раньше здесь был жёстко прописан путь конкретной
# машины; теперь — система. (для воспроизведения замеров без личных путей)
import tempfile as _tf
_TEMP = os.path.join(_tf.gettempdir(), 'opencode')
import ctypes
import numpy as np

DLL = os.path.join(_TEMP, 'aibrush-venv\\lib\\site-packages\\numpy.libs\\libscipy_openblas64_-13e2df515630b4a41f92893938845698.dll')
lib = ctypes.CDLL(DLL)
ddot = getattr(lib, 'scipy_cblas_ddot64_')
ddot.restype = ctypes.c_double
ddot.argtypes = [ctypes.c_int64, ctypes.POINTER(ctypes.c_double), ctypes.c_int64,
                 ctypes.POINTER(ctypes.c_double), ctypes.c_int64]

_u = ctypes.CDLL('ucrtbase')
_u.fma.restype = ctypes.c_double
_u.fma.argtypes = [ctypes.c_double] * 3
fma = _u.fma
f = np.float64

def model(x, y, n):
    m = n // 16
    if m:
        acc = np.zeros((4, 4), np.float64)
        for b in range(m):
            for k in range(4):
                for j in range(4):
                    i = 16 * b + 4 * k + j
                    acc[k, j] = fma(x[i], y[i], acc[k, j])
        T = np.stack([acc[:, 0] + acc[:, 2], acc[:, 1] + acc[:, 3]], 1)
        W = (T[0] + T[1]) + (T[2] + T[3])
        d = float(W[0] + W[1])
    else:
        d = 0.0
    for i in range(16 * m, n):
        d = float(d + y[i] * x[i])
    return d

rng = np.random.default_rng(21)
всего = плох = 0
плохие = []
for проба in range(400):
    n = int(rng.integers(1, 400))
    ox = int(rng.integers(0, 8))
    oy = int(rng.integers(0, 8))
    scale = float(rng.choice([1.0, 1e-8, 1e8, 3.7]))
    bx = rng.standard_normal(n + 16) * scale
    by = rng.standard_normal(n + 16) * scale
    p1 = (ctypes.c_double * n).from_address(bx.ctypes.data + 8 * ox)
    p2 = (ctypes.c_double * n).from_address(by.ctypes.data + 8 * oy)
    r = ddot(n, p1, 1, p2, 1)
    m = model(bx[ox:ox + n], by[oy:oy + n], n)
    всего += 1
    if f(r).tobytes() != f(m).tobytes():
        плох += 1
        плохие.append((n, ox, oy, scale))
print('проб %d · расхождений %d' % (всего, плох))
for p in плохие[:10]:
    print('  n=%d ox=%d oy=%d scale=%g' % p)
