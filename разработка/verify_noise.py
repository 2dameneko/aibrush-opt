# -*- coding: utf-8 -*-
"""Побитовая сверка `noise_f64` с движком на НАСТОЯЩИХ вызовах (`dump_noise.py`).

    python verify_noise.py
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б.noise_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
                        ctypes.c_double]

данные = np.load(os.path.join(ЗДЕСЬ, 'out', 'noise_dump.npz'))
вызовов = 0
плохо = 0
i = 0
while 'с_%d' % i in данные:
    с = np.ascontiguousarray(данные['с_%d' % i], np.uint64)
    n = int(данные['n_%d' % i])
    m = int(данные['m_%d' % i])
    мас = float(данные['мас_%d' % i])
    эталон = данные['о_%d' % i]
    out = np.empty((n, m), np.float64)
    б.noise_f64(с.ctypes.data, out.ctypes.data, n, m, мас)
    вызовов += 1
    if not np.array_equal(out.view(np.uint64), эталон.view(np.uint64)):
        плохо += 1
        if плохо <= 4:
            d = int((out.view(np.uint64) != эталон.view(np.uint64)).sum())
            print('!! #%d n=%d m=%d мас=%s · расхождений %d из %d'
                  % (i, n, m, мас, d, эталон.size))
    i += 1

print('\n_шум — сверка с оригиналом:')
print('   вызовов %d · несовпало %d %s' % (вызовов, плохо, '✓' if плохо == 0 else '✗'))
sys.exit(1 if плохо else 0)