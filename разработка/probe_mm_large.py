# -*- coding: utf-8 -*-
"""Проверка порядка суммирования BLAS на РЕАЛЬНЫХ больших матрицах движка (n до 10^5).

Матрицы — настоящие БАЗИС/ОБРАТНО; сверяем побитово с Rust-режимами probe_mm.
Важно: у больших n BLAS может сменить порядок (блоки, SIMD).
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = r'E:\Neural\aibrush-opt\разработка'
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б.mm_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                     ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]

ЛЯМБДА = np.linspace(400.0, 700.0, 12)
сиг = lambda x: 1.0 / (1.0 + np.exp(-x))
БАЗИС = np.stack([сиг((ЛЯМБДА - 588.0) / 13.0), 1.0 - сиг((492.0 - ЛЯМБДА) / 13.0) - сиг((ЛЯМБДА - 588.0) / 13.0),
                  сиг((492.0 - ЛЯМБДА) / 13.0)], axis=1)
ОБРАТНО = np.linalg.pinv(БАЗИС)

г = np.random.default_rng(0)


def сверка(а, б_м, подпись):
    а = np.ascontiguousarray(а, np.float64)
    б_м = np.ascontiguousarray(б_м, np.float64)
    n, к = а.shape
    м = б_м.shape[1]
    эталон = а @ б_м
    out = np.empty((n, м), np.float64)
    ок = []
    for режим in range(10):
        б.mm_f64(а.ctypes.data, б_м.ctypes.data, out.ctypes.data, n, к, м, режим)
        if np.array_equal(out.view(np.uint64), эталон.view(np.uint64)):
            ок.append(режим)
    print('%-44s n=%d м=%d → режимы %s' % (подпись, n, м, ок))


for n in (400, 5000, 40000, 200000):
    ц = г.uniform(0.0, 1.0, (n, 3)) * 30.0 - 15.0
    сверка(ц, БАЗИС.T, 'ц(n,3) @ БАЗИС.T(3,12)  [в_кс]')
    р = г.uniform(0.0, 1.0, (n, 12)) ** 3
    сверка((р - 0.008) / 0.977, ОБРАТНО.T, 'норм(n,12) @ ОБРАТНО.T(12,3)  [из_кс]')
    кс = г.uniform(-1.0, 1.0, (n, 24))
    сверка(кс, np.eye(24)[:, :3], 'кс(n,24) @ (24,3)')
print('\nпроверено')
