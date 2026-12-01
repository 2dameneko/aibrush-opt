# -*- coding: utf-8 -*-
"""Rust parная_сумма vs Python-модель C pairwise vs np.sum — на одних и тех же массивах.

Если Python-модель совпадает с numpy, а Rust нет — ошибка в Rust; если обе нет — у numpy иной путь.
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б.parnaya_summ_f64.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
б.parnaya_summ_f64.restype = ctypes.c_double


def сумма_с(a, граница=128, блока=8):
    if len(a) < 8:
        res = 0.0
        for x in a:
            res += x
        return res
    if len(a) <= граница:
        главный = (len(a) // блока) * блока
        r = [0.0] * блока
        i = 0
        while i < главный:
            for j in range(блока):
                r[j] += a[i + j]
            i += блока
        s = ((r[0] + r[1]) + (r[2] + r[3])) + ((r[4] + r[5]) + (r[6] + r[7]))
        for x in a[главный:]:
            s += x
        return s
    n2 = len(a) // 2
    n2 -= n2 % 8
    return сумма_с(a[:n2]) + сумма_с(a[n2:])


данные = np.load(os.path.join(ЗДЕСЬ, 'out', 'rovnyat_full.npz'))
for i in range(0, 12):
    if 'V_%d' % i not in данные:
        continue
    а = np.ascontiguousarray(данные['V_%d' % i], np.float64).ravel()
    нп = float(np.sum(а))
    наша_пи = сумма_с(list(а))
    ру = б.parnaya_summ_f64(а.ctypes.data, а.size)

    def ок(x, y):
        return np.array_equal(np.float64(x).view(np.uint64), np.float64(y).view(np.uint64))

    print('#%-2d n=%-6d numpy=%.17g · пи=%s · rust=%s' % (
        i, а.size, нп, '✓' if ок(наша_пи, нп) else '✗', '✓' if ок(ру, нп) else '✗'))
    if not ок(ру, наша_пи):
        d = а.size
        print('     руст≠пи: пи=%.17g руст=%.17g' % (наша_пи, ру))
