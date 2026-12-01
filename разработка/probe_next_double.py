# -*- coding: utf-8 -*-
"""Разбираем, как numpy делает double из PCG64: сверить сырые uint64 с Generator.random()."""
import numpy as np
from numpy.random import PCG64, Generator

б = PCG64(42)
сырые = б.random_raw(8)
г = Generator(PCG64(42).state and PCG64(42))  # noqa
г2 = Generator(PCG64(42))
плотные = г2.random(8)

М = 1.0 / 9007199254740992.0

for имя, кандидат in [
    ('uint64>>11 * 2^-53', lambda u: (u >> 11) * М),
    ('uint64/2^64', lambda u: u / 18446744073709551616.0),
    ('(u>>12)*2^-52 лин', lambda u: (u >> 12) * (1.0 / 4503599627370496.0)),
]:
    a = np.array([кандидат(int(u)) for u in сырые[:8]])
    print('%-22s совпало с numpy: %s' % (имя, np.array_equal(a, плотные)))

print('numpy:', ['%.17f' % x for x in плотные])
print('сырые:', list(сырые))
print('сдвиг>>11:', ['%.17f' % ((u >> 11) * М) for u in сырые])
