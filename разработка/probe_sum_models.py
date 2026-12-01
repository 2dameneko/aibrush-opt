# -*- coding: utf-8 -*-
"""Какая модель np.sum(float64) на самом деле: последовательная, pairwise, SIMD-npyv_sum.

Тестируем на реальных массивах из снимка и на случайных длинах.
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б.parnaya_summ_f64.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
б.parnaya_summ_f64.restype = ctypes.c_double


def один_акк(a):
    s = -0.0
    for x in a:
        s += x
    return s


def восьми(a):
    """pairwise: 8 аккумуляторов, потом pairwise, остаток."""
    n = len(a)
    if n < 8:
        s = -0.0
        for x in a:
            s += x
        return s
    if n <= 128:
        главный = (n // 8) * 8
        r = [-0.0] * 8
        for i in range(0, главный, 8):
            for j in range(8):
                r[j] += a[i + j]
        s = ((r[0] + r[1]) + (r[2] + r[3])) + ((r[4] + r[5]) + (r[6] + r[7]))
        for i in range(главный, n):
            s += a[i]
        return s
    n2 = n // 2
    n2 -= n2 % 8
    return восьми(a[:n2]) + восьми(a[n2:])


def npyv_sum(a, L=4):
    """SIMD-акк по полосам, затем pairwise полос."""
    n = len(a)
    if n < L:
        s = -0.0
        for x in a:
            s += x
        return s
    r = [0.0] * L
    главный = (n // L) * L
    for i in range(0, главный, L):
        for j in range(L):
            r[j] += a[i + j]
    while len(r) > 1:
        новые = []
        for k in range(0, len(r) - 1, 2):
            новые.append(r[k] + r[k + 1])
        if len(r) % 2:
            новые.append(r[-1])
        r = новые
    s = r[0]
    for i in range(главный, n):
        s += a[i]
    return s


def ок(x, y):
    return np.array_equal(np.float64(x).view(np.uint64), np.float64(y).view(np.uint64))


данные = np.load(os.path.join(ЗДЕСЬ, 'out', 'rovnyat_full.npz'))
модели = [('один', один_акк), ('8акк', восьми)] + [('simd%d' % L, lambda a, L=L: npyv_sum(a, L))
                                                 for L in (2, 4, 8)]
for i in range(0, 8):
    if 'V_%d' % i not in данные:
        continue
    а = np.ascontiguousarray(данные['V_%d' % i], np.float64).ravel()
    нп = float(np.sum(а))
    ли = list(а)
    резу = {}
    for имя, ф in модели:
        резу[имя] = ок(ф(ли), нп)
    print('#%-2d n=%-6d numpy=%.17g %s' % (i, а.size, нп,
        ' '.join('%s=%s' % (имя, '✓' if ок else '✗') for имя, ок in резу.items())))
