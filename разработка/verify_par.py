# -*- coding: utf-8 -*-
"""Побитовая сверка параллельных ядер (этап 8) с последовательными: blur121 и splat9.

    python verify_par.py [--ядер 2 4 8]
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))

б.blur121_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                          ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]
б.blur121_par_f64.argtypes = б.blur121_f64.argtypes + [ctypes.c_size_t]
б.splat_scratch_len.argtypes = [ctypes.c_size_t] * 3
б.splat_scratch_len.restype = ctypes.c_size_t
б.splat9_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
                         ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p,
                         ctypes.c_void_p]
б.splat9_f64.restype = ctypes.c_size_t
б.splat9_par_f64.argtypes = б.splat9_f64.argtypes + [ctypes.c_size_t]
б.splat9_par_f64.restype = ctypes.c_size_t


def ядра_списка():
    я = [2, 3, 4, 8, 16]
    return [j for j in я]


def сверка_blur():
    г = np.random.default_rng(0)
    плохо = 0
    всего = 0
    for (h, w, раз) in ((40, 60, 1), (100, 150, 2), (300, 500, 4), (5, 900, 3), (900, 5, 2),
                         (1400, 1049, 2), (7, 7, 1)):
        a = np.ascontiguousarray(г.uniform(0, 1, (h, w)), np.float64)
        out1 = np.empty((h, w)); b1 = np.empty((h, w)); c1 = np.empty((h, w))
        б.blur121_f64(a.ctypes.data, out1.ctypes.data, b1.ctypes.data, c1.ctypes.data, h, w, раз)
        всего += 1
        for я in ядра_списка():
            if я > h:
                continue
            out2 = np.empty((h, w)); b2 = np.empty((h, w)); c2 = np.empty((h, w))
            б.blur121_par_f64(a.ctypes.data, out2.ctypes.data, b2.ctypes.data, c2.ctypes.data,
                              h, w, раз, я)
            if not np.array_equal(out1.view(np.uint64), out2.view(np.uint64)):
                плохо += 1
                print('!! blur %dx%d раз=%d ядер=%d: %d/%d' % (
                    h, w, раз, я, int((out1.view(np.uint64) != out2.view(np.uint64)).sum()), out1.size))
            всего += 1
    return всего, плохо


def сверка_splat():
    г = np.random.default_rng(1)
    плохо = 0
    всего = 0
    for (bw, bh, n, k) in ((70, 52, 800, 8), (30, 20, 100, 3), (400, 300, 3000, 8),
                            (10, 10, 7, 2), (1400, 525, 5000, 8)):
        xs = г.uniform(0, 1, n); ys = г.uniform(0, 1, n)
        wei = г.uniform(0, 1, (n, k))
        xs = np.ascontiguousarray(xs); ys = np.ascontiguousarray(ys); wei = np.ascontiguousarray(wei)
        m = int(б.splat_scratch_len(bw, bh, k))
        с1 = np.empty(m); out1 = np.empty((k, bh, bw))
        n1 = б.splat9_f64(xs.ctypes.data, ys.ctypes.data, n, bw, bh, wei.ctypes.data, k,
                          out1.ctypes.data, с1.ctypes.data)
        всего += 1
        for я in ядра_списка():
            if я > k:
                continue
            с2 = np.empty(m); out2 = np.empty((k, bh, bw))
            n2 = б.splat9_par_f64(xs.ctypes.data, ys.ctypes.data, n, bw, bh, wei.ctypes.data, k,
                                  out2.ctypes.data, с2.ctypes.data, я)
            if n1 != n2:
                плохо += 1
                print('!! splat годив %d != %d (ядер %d)' % (n1, n2, я))
            if not np.array_equal(out1.view(np.uint64), out2.view(np.uint64)):
                плохо += 1
                print('!! splat %dx%d n=%d k=%d ядер=%d: %d/%d' % (
                    bw, bh, n, k, я, int((out1.view(np.uint64) != out2.view(np.uint64)).sum()), out1.size))
            всего += 1
    return всего, плохо


if __name__ == '__main__':
    в1, п1 = сверка_blur()
    в2, п2 = сверка_splat()
    print('\nblur121: %d сравнений · несовпало %d %s' % (в1, п1, '✓' if п1 == 0 else '✗'))
    print('splat9:  %d сравнений · несовпало %d %s' % (в2, п2, '✓' if п2 == 0 else '✗'))
    sys.exit(1 if (п1 or п2) else 0)
