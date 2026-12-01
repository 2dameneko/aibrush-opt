# -*- coding: utf-8 -*-
"""parная_сумма Rust против np.sum на настоящих массивах (#1..#9).

    python probe_sum.py
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б.parnaya_summ_f64.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
б.parnaya_summ_f64.restype = ctypes.c_double


def наша_сумма(a):
    a = np.ascontiguousarray(a, np.float64)
    return б.parnaya_summ_f64(a.ctypes.data, a.size)


данные = np.load(os.path.join(ЗДЕСЬ, 'out', 'rovnyat_full.npz'))
for i in range(0, 12):
    if 'V_%d' % i not in данные:
        continue
    V = данные['V_%d' % i]
    # если нет пощадки, возьмём просто весь массив
    а = (V * 1.0).ravel()
    нп = float(np.sum(а))
    ру = наша_сумма(а)
    ок = (np.float64(нп).view(np.uint64) == np.float64(ру).view(np.uint64)
          if np.float64(ру).view(np.uint64).size == 1 else False)
    ок = np.array_equal(np.array([нп]).view(np.uint64), np.array([ру]).view(np.uint64))
    print('#%d n=%d numpy=%.17g rust=%.17g %s' % (i, а.size, нп, ру, '✓' if ок else '✗'))
