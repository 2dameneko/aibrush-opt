# -*- coding: utf-8 -*-
"""Определяем точный порядок np.sum по непрерывному float64: перебираем варианты pairwise.

Пишем кандидатов (разные правила split и 8 аккумуляторов) и проверяем на 400 случайных длинах.
"""

import numpy as np
import random


def сумма_вход(a):
    return float(np.sum(a))


def кандидат(a, вариант, граница=128, блока=8):
    if len(a) == 0:
        return 0.0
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
    # варианты split
    half = len(a) // 2
    if вариант == 'вниз8':
        half -= half % блока
    elif вариант == 'вниз4':
        half -= half % 4
    elif вариант == 'вниз16':
        half -= half % 16
    elif вариант == 'вверх8':
        half = (half + блока - 1) // блока * блока
    # 'сырой' — без округления
    return кандидат(a[:half], вариант, граница, блока) + кандидат(a[half:], вариант, граница, блока)


г = np.random.default_rng(1)
длины = list(range(129, 300)) + [1000, 2000, 4096, 5000, 8192, 10000, 20000]
тесты = []
for n in длины:
    a = г.standard_normal(n) * 1e3 + г.uniform(0, 1)
    тесты.append((n, a))

for вариант in ('вниз8', 'вниз4', 'вниз16', 'вверх8', 'сырой'):
    плохо = []
    for n, a in тесты:
        если = сумма_вход(a)
        наш = кандидат(a, вариант)
        if np.array_equal(np.float64(если).view(np.uint64), np.float64(наш).view(np.uint64)):
            continue
        плохо.append(n)
    print('%-8s несовпало %d из %d: %s' % (вариант, len(плохо), len(тесты), плохо[:15]))

# проверим ещё границы 128..130 и точную границу: может быть 128 — не 128
for граница in (128, 64, 256, 1024):
    плохо = []
    for n, a in тесты:
        если = сумма_вход(a)
        наш = кандидат(a, 'вниз8', граница)
        if not np.array_equal(np.float64(если).view(np.uint64), np.float64(наш).view(np.uint64)):
            плохо.append(n)
    print('граница %d: несовпало %d' % (граница, len(плохо)))
