# -*- coding: utf-8 -*-
"""Для n=10000, 20000 ищем правильное место разреза: brute force half."""

import numpy as np

г = np.random.default_rng(3)


def сумма_вход(a):
    return float(np.sum(a))


def кандидат(a, граница=128, блока=8):
    if len(a) < 8:
        s = 0.0
        for x in a:
            s += x
        return s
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
    half = len(a) // 2
    return кандидат(a[:half]) + кандидат(a[half:])


def равно(a, b):
    return np.array_equal(np.float64(a).view(np.uint64), np.float64(b).view(np.uint64))


for n in (10000, 20000, 8192, 4096, 5000):
    a = г.standard_normal(n) * 1e3 + г.uniform(0, 1)
    эталон = сумма_вход(a)
    найдено = []
    for half in range(n // 2 - 40, n // 2 + 40):
        if half <= 0:
            continue
        наш = кандидат(a[:half]) + кандидат(a[half:])
        if равно(наш, эталон):
            найдено.append(half)
    print('n=%d · подходит half: %s · default %d' % (n, найдено[:12], n // 2))
