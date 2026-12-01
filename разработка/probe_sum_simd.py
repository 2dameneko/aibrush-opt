# -*- coding: utf-8 -*-
"""Порядок np.sum(float64) — модель SIMD-reduce с L полосами (numpy BINARY_REDUCE_LOOP).

Проверяем: акк по полосам (шаг L), затем pairwise по полосам, затем хвост подряд.
"""

import numpy as np


def кандидат(a, L):
    n = len(a)
    if n < L:
        s = 0.0
        for x in a:
            s += x
        return s
    r = [0.0] * L
    блок = (n // L) * L
    i = 0
    while i < блок:
        for j in range(L):
            r[j] += a[i + j]
        i += L
    # pairwise свёртка полос (как npyv_sum: попарно)
    уровни = r[:]
    while len(уровни) > 1:
        новые = []
        for k in range(0, len(уровни) - 1, 2):
            новые.append(уровни[k] + уровни[k + 1])
        if len(уровни) % 2:
            новые.append(уровни[-1])
        уровни = новые
    s = уровни[0]
    for x in a[блок:]:
        s += x
    return s


г = np.random.default_rng(2)
тесты = []
for n in list(range(1, 300)) + [1000, 2000, 4096, 5000, 8192, 10000, 12345, 20000, 65536]:
    a = г.standard_normal(n) * 1e3 + г.uniform(0, 1)
    тесты.append((n, a))

for L in (2, 4, 8, 16, 32):
    плохо = []
    for n, a in тесты:
        если = float(np.sum(a))
        наш = кандидат(a, L)
        if not np.array_equal(np.float64(если).view(np.uint64), np.float64(наш).view(np.uint64)):
            плохо.append(n)
    print('полос %2d: несовпало %d из %d %s' % (L, len(плохо), len(тесты), плохо[:12]))
