# -*- coding: utf-8 -*-
"""Порядок BLAS для n=1: dgemv может отличаться от dgemm. Проверяем все режимы mm_f64 на одном векторе."""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б.mm_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                     ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]

sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))
from кисть import краска                                       # noqa: E402

БАЗ_Т = np.ascontiguousarray(краска.БАЗИС.T)
ОБР_Т = np.ascontiguousarray(краска.ОБРАТНО.T)

# один вектор: в_кс — rgb (1,3) @ (3,12); из_кс — x (1,12) @ (12,3)
rgb = np.array([[0.44478911523309128, 0.35725249207256904, 0.36665353123932931]])
a = np.ascontiguousarray(rgb, np.float64)
m_np = rgb @ БАЗ_Т
out = np.empty((1, 12), np.float64)
хороших = []
for режим in range(10):
    б.mm_f64(a.ctypes.data, БАЗ_Т.ctypes.data, out.ctypes.data, 1, 3, 12, режим)
    if np.array_equal(out.view(np.uint64), m_np.view(np.uint64)):
        хороших.append(режим)
print('в_кс на n=1: совпало режимов', хороших)

x = np.random.default_rng(0).uniform(0, 1, (1, 12))
m_np = x @ ОБР_Т
a = np.ascontiguousarray(x, np.float64)
out = np.empty((1, 3), np.float64)
хороших = []
for режим in range(10):
    б.mm_f64(a.ctypes.data, ОБР_Т.ctypes.data, out.ctypes.data, 1, 12, 3, режим)
    if np.array_equal(out.view(np.uint64), m_np.view(np.uint64)):
        хороших.append(режим)
print('из_кс на n=1: совпало режимов', хороших)
print('numpy:', m_np)
out2 = np.empty((1, 3), np.float64)
б.mm_f64(a.ctypes.data, ОБР_Т.ctypes.data, out2.ctypes.data, 1, 12, 3, 2)
print('наш режим 2:', out2)

# а на больших n — то же самое?
x_big = np.random.default_rng(0).uniform(0, 1, (500, 12))
m_big = x_big @ ОБР_Т
a_big = np.ascontiguousarray(x_big, np.float64)
out_big = np.empty((500, 3), np.float64)
хороших = []
for режим in range(10):
    б.mm_f64(a_big.ctypes.data, ОБР_Т.ctypes.data, out_big.ctypes.data, 500, 12, 3, режим)
    if np.array_equal(out_big.view(np.uint64), m_big.view(np.uint64)):
        хороших.append(режим)
print('из_кс на n=500: совпало режимов', хороших)
