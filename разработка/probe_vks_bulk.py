# -*- coding: utf-8 -*-
"""Проверка bulk: inline из_кс/в_кс против numpy на больших n (там dgemm, режим 2)."""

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


def сверка(имя, наш, эталон):
    d = (наш.view(np.uint64) != эталон.view(np.uint64))
    print('%-24s %s · расхождений %d/%d' % (имя, '✓' if not d.any() else '✗', int(d.sum()),
                                            эталон.size))


for n in (1, 2, 5, 500):
    кс = np.ascontiguousarray(г.uniform(0, 1, (n, 24)))
    эт = краска.из_кс(кс)
    сыр = кс.ctypes.data
    out = np.empty((n, 3))
    for i in range(n):
        б.iks_one_f64(сыр + i * 24 * 8, ОБР_Т.ctypes.data, 12, краска._ПОЛ, краска._ПОТОЛОК,
                      out.ctypes.data + i * 3 * 8)
    сверка('из_кс n=%d inline' % n, out, эт)

for n in (1, 2, 5, 500):
    rgb = np.ascontiguousarray(г.uniform(0, 1, (n, 3)))
    эт = краска.в_кс(rgb)
    сыр = rgb.ctypes.data
    out = np.empty((n, 24))
    for i in range(n):
        б.vks_one_f64(сыр + i * 3 * 8, БАЗ_Т.ctypes.data, 12, краска._ПОЛ, краска._ПОТОЛОК,
                      краска._РАССЕЯНИЕ0, out.ctypes.data + i * 24 * 8)
    сверка('в_кс n=%d inline' % n, out, эт)
