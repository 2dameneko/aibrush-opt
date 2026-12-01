# -*- coding: utf-8 -*-
"""Проверить 32-битную ветку bounded integers numpy (small bounds идут через next_uint32)."""

import numpy as np
from numpy.random import PCG64, Generator

М32 = (1 << 32) - 1


class Поток:
    """next_uint64 → next_uint32 с половинной буферизацией, как PCG64."""

    def __init__(self, сид):
        self.б = PCG64(сид)
        self.has = 0
        self.u = 0

    def next64(self):
        return int(self.б.random_raw(1)[0])

    def next32(self):
        if self.has:
            self.has = 0
            return self.u
        n = self.next64()
        self.has = 1
        self.u = n >> 32
        return n & М32


def маска32(maxv):
    m = maxv
    for с in (1, 2, 4, 8, 16):
        m |= m >> с
    return m & М32


def masked32(п, off, rng, n):
    mask = маска32(rng)
    out = []
    while len(out) < n:
        v = п.next32() & mask
        if v <= rng:
            out.append(v)
    return out


def lemire32(п, off, rng, n):
    rng_excl = rng + 1
    threshold = (М32 - rng) % rng_excl
    out = []
    while len(out) < n:
        m = п.next32() * rng_excl
        leftover = m & М32
        while leftover < threshold:
            m = п.next32() * rng_excl
            leftover = m & М32
        out.append(m >> 32)
    return out


for (lo, hi, n) in ((0, 100, 30), (0, 7, 30), (5, 1000, 30)):
    numpy = Generator(PCG64(42)).integers(lo, hi, n)
    rng = (hi - lo) - 1
    a = masked32(Поток(42), 0, rng, n)
    b = lemire32(Поток(42), 0, rng, n)
    print('low=%d high=%d · masked32 %s · lemire32 %s' % (
        lo, hi, np.array_equal(np.array([lo + x for x in a]), numpy),
        np.array_equal(np.array([lo + x for x in b]), numpy)))
    print('   numpy:', list(numpy)[:8], '· masked:', a[:8], '· lemire:', b[:8])
