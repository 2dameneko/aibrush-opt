# -*- coding: utf-8 -*-
"""Сверка `np.log1p`/`np.exp` с Си-рантаймом (math.log1p/math.exp): тот же бит или нет."""

import math

import numpy as np

г = np.random.default_rng(0)
x = г.uniform(-0.9, 3.0, 200000)
б = np.log1p(x)
b_math = np.array([math.log1p(float(v)) for v in x])
print('log1p: совпало бит в бит:', np.array_equal(б.view(np.uint64), b_math.view(np.uint64)))
if not np.array_equal(б.view(np.uint64), b_math.view(np.uint64)):
    d = np.log1p(x) - np.array([math.log1p(float(v)) for v in x])
    print('  максимум разницы:', d.max(), '· число расхождений:', int((d != 0).sum()))

y = г.uniform(-700, 700, 200000)
б = np.exp(y)
e_math = np.array([math.exp(float(v)) for v in y])
print('exp:   совпало бит в бит:', np.array_equal(б.view(np.uint64), e_math.view(np.uint64)))
if not np.array_equal(б.view(np.uint64), e_math.view(np.uint64)):
    print('  число расхождений:', int((б != e_math).sum()))
