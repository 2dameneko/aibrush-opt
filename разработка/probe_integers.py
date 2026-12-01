# -*- coding: utf-8 -*-
"""Каким методом numpy делает bounded integers: masked или Lemire. Сверка с Generator.integers."""

import numpy as np
from numpy.random import PCG64, Generator

М64 = (1 << 64) - 1


def маска(maxv):
    m = maxv
    for с in (1, 2, 4, 8, 16, 32):
        m |= m >> с
    return m & М64


def masked(б, low, high, n):
    rng = (high - low) - 1
    mask = маска(rng)
    out = []
    while len(out) < n:
        v = int(б.random_raw(1)[0]) & mask
        if v <= rng:
            out.append(low + v)
    return out


def lemire(б, low, high, n):
    rng = (high - low) - 1
    rng_excl = rng + 1
    threshold = (М64 - rng) % rng_excl
    out = []
    while len(out) < n:
        u = int(б.random_raw(1)[0])
        m = u * rng_excl
        leftover = m & М64
        while leftover < threshold:
            u = int(б.random_raw(1)[0])
            m = u * rng_excl
            leftover = m & М64
        out.append(low + (m >> 64))
    return out


for (lo, hi, n) in ((0, 100, 40), (0, 7, 40), (0, 2 ** 31, 40), (5, 1000, 40)):
    numpy = Generator(PCG64(42)).integers(lo, hi, n)
    a = masked(PCG64(42), lo, hi, n)
    b = lemire(PCG64(42), lo, hi, n)
    print('low=%d high=%d · masked %s · lemire %s' % (lo, hi,
                                                     np.array_equal(np.array(a), numpy),
                                                     np.array_equal(np.array(b), numpy)))
    print('   numpy:', list(numpy)[:8], '· masked:', a[:8], '· lemire:', b[:8])
