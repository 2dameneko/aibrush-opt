# -*- coding: utf-8 -*-
"""Кто такие малые n у scipy_cblas_ddot64_: mul+add последовательно или fma-цепочка?
Плюс как зависят от выравнивания (ox, oy) — для n до 40."""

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

def seq_muladd(x, y, n):
    s = 0.0
    for i in range(n):
        s = float(f(s + y[i] * x[i]))
    return s

def seq_fma(x, y, n):
    s = 0.0
    for i in range(n):
        s = fma(y[i], x[i], s)
    return s

rng = np.random.default_rng(9)
bufx = rng.standard_normal(300)
bufy = rng.standard_normal(300)
bxa, bya = bufx.ctypes.data, bufy.ctypes.data
print('align x%%64=%d y%%64=%d' % (bxa % 64, bya % 64))

def real_ddot(ox, oy, n):
    p1 = (ctypes.c_double * n).from_address(bxa + 8 * ox)
    p2 = (ctypes.c_double * n).from_address(bya + 8 * oy)
    return ddot(n, p1, 1, p2, 1)

def bits(v):
    return f(v).tobytes()

for n in (1, 2, 3, 5, 9, 15):
    res = {}
    for ox in range(8):
        for oy in range(8):
            r = bits(real_ddot(ox, oy, n))
            m1 = bits(seq_muladd(bufx[ox:ox + n], bufy[oy:oy + n], n))
            m2 = bits(seq_fma(bufx[ox:ox + n], bufy[oy:oy + n], n))
            tag = 'muladd' if r == m1 else ('fma' if r == m2 else 'ДРУГОЕ')
            res[tag] = res.get(tag, 0) + 1
    print('n=%2d:' % n, res)
