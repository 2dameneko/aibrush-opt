# -*- coding: utf-8 -*-
"""Точные формулы numpy для uniform/normal: сверить с ручной сборкой из сырого потока."""

import numpy as np
from numpy.random import PCG64, Generator

з = 42
г = Generator(PCG64(з))
у = г.uniform(2.0, 5.0, 9)
н = Generator(PCG64(з)).standard_normal(9)
у2 = Generator(PCG64(з)).uniform(0.0, 1.0, 9)
н2 = Generator(PCG64(з)).normal(0.0, 1.0, 9)

# ручная сборка: тот же поток, свои формулы
сырые = PCG64(з).random_raw(18 + 32)
М = 1.0 / 9007199254740992.0
р = [(int(u) >> 11) * М for u in сырые]
руч_у = [2.0 + (5.0 - 2.0) * р[i] for i in range(9)]
руч_н = [float(x) for x in н]

print('uniform: numpy vs low+diff*random:', np.array_equal(np.array(руч_у), у))
print('uniform(0,1) == random:', np.array_equal(у2, г.random(9)))
print('normal vs standard_normal:', np.array_equal(н, н2))
print('первые uniform:', ['%.17f' % x for x in у[:4]])
print('первые normal:', ['%.17f' % x for x in н[:4]])
print('numpy uniform коды:', у[:3].view(np.uint64), 'normal коды:', н[:3].view(np.uint64))
