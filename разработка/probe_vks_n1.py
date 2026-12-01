# -*- coding: utf-8 -*-
"""Сверка одного пикселя в_кс/из_кс: мой inline (vks_one/iks_one) против numpy (n=1) и bulk.

numpy при n=1 идёт через gemv/blas, а на большом n через dgemm — порядок разный. Проверяем,
какой режим нужен на каком пути, чтобы выбрать точный.
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б.vks_one_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_double,
                           ctypes.c_double, ctypes.c_double, ctypes.c_void_p]
б.iks_one_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_double,
                          ctypes.c_double, ctypes.c_void_p]

sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))
from кисть import краска                                       # noqa: E402

БАЗ_Т = np.ascontiguousarray(краска.БАЗИС.T)
ОБР_Т = np.ascontiguousarray(краска.ОБРАТНО.T)
г = np.random.default_rng(5)

# --- из_кс n=1
кс = г.uniform(0, 1, (1, 24))
эт = краска.из_кс(кс)[0]
our = np.empty(3)
б.iks_one_f64(кс.ctypes.data, ОБР_Т.ctypes.data, 12, краска._ПОЛ, краска._ПОТОЛОК, our.ctypes.data)
print('из_кс n=1: inline==numpy', np.array_equal(our.view(np.uint64), эт.view(np.uint64)))
print('  numpy', эт, '· inline', our)

# --- из_кс на bulk (m=500)
кс = г.uniform(0, 1, (500, 24))
эт = краска.из_кс(кс)
our = np.empty(500 * 3)
for i in range(500):
    б.iks_one_f64(кс.ctypes.data + i * 24 * 8, ОБР_Т.ctypes.data, 12, краска._ПОЛ, краска._ПОТОЛОК,
                  our.data + i * 3 * 8)
our = our.reshape(500, 3)
d = (our.view(np.uint64) != эт.view(np.uint64))
print('из_кс bulk inline==numpy', not d.any(), '· расхождений', int(d.sum()), '/', эт.size)

# --- в_кс n=1
rgb = г.uniform(0, 1, (1, 3))
эт = краска.в_кс(rgb)[0]
our = np.empty(24)
б.vks_one_f64(rgb.ctypes.data, БАЗ_Т.ctypes.data, 12, краска._ПОЛ, краска._ПОТОЛОК, краска._РАССЕЯНИЕ0,
              our.ctypes.data)
print('в_кс n=1: inline==numpy', np.array_equal(our.view(np.uint64), эт.view(np.uint64)))

# --- в_кс на bulk
rgb = г.uniform(0, 1, (500, 3))
эт = краска.в_кс(rgb)
our = np.empty(500 * 24)
for i in range(500):
    б.vks_one_f64(rgb.ctypes.data + i * 3 * 8, БАЗ_Т.ctypes.data, 12, краска._ПОЛ, краска._ПОТОЛОК,
                  краска._РАССЕЯНИЕ0, our.data + i * 24 * 8)
our = our.reshape(500, 24)
d = (our.view(np.uint64) != эт.view(np.uint64))
print('в_кс bulk inline==numpy', not d.any(), '· расхождений', int(d.sum()), '/', эт.size)
