# -*- coding: utf-8 -*-
"""Сверка Rust-RNG с numpy: сырой поток, random, uniform, normal, integers — побитово на десятках сидов.

Каждый метод — на СВЕЖЕМ генераторе: numpy сравнивается с одного и того же состояния.
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = r'E:\Neural\aibrush-opt\разработка'
DLL = os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll')
б = ctypes.CDLL(DLL)

б.rng_new.argtypes = [ctypes.c_uint64, ctypes.c_void_p, ctypes.c_size_t]
б.rng_new.restype = ctypes.c_void_p
б.rng_free.argtypes = [ctypes.c_void_p]
б.rng_fill_raw.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
б.rng_fill_double.argtypes = б.rng_fill_raw.argtypes
б.rng_fill_uniform.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                               ctypes.c_double, ctypes.c_double]
б.rng_fill_normal.argtypes = б.rng_fill_uniform.argtypes
б.rng_fill_integers.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                ctypes.c_int64, ctypes.c_int64]


def наш(сид, spawn=None):
    сп = None
    if spawn:
        массив = (ctypes.c_uint64 * len(spawn))(*spawn)
        сп = ctypes.cast(массив, ctypes.c_void_p)
    return б.rng_new(сид, сп, len(spawn or ()))


def буфер(n, тип=np.float64):
    return np.empty(n, тип)


плохо = []
СИДЫ = (0, 1, 5, 42, 7, 12345, 2 ** 40, 999999)

for сид in СИДЫ:
    n = 3000

    # --- сырой поток
    р = наш(сид)
    сырые = буфер(n, np.uint64)
    б.rng_fill_raw(р, сырые.ctypes.data, n)
    б.rng_free(р)
    если = np.array(np.random.Generator(np.random.PCG64(сид)).bit_generator.random_raw(n), np.uint64)
    if not np.array_equal(сырые, если):
        плохо.append('raw сид %d: %d/%d' % (сид, int((сырые != если).sum()), n))

    # --- random (next_double)
    р = наш(сид)
    д = буфер(n)
    б.rng_fill_double(р, д.ctypes.data, n)
    б.rng_free(р)
    если = np.random.Generator(np.random.PCG64(сид)).random(n)
    if not np.array_equal(д, если):
        плохо.append('random сид %d: %d/%d' % (сид, int((д != если).sum()), n))

    # --- uniform(2, 5)
    р = наш(сид)
    у = буфер(n)
    б.rng_fill_uniform(р, у.ctypes.data, n, 2.0, 5.0)
    б.rng_free(р)
    если = np.random.Generator(np.random.PCG64(сид)).uniform(2.0, 5.0, n)
    if not np.array_equal(у, если):
        плохо.append('uniform сид %d: %d/%d' % (сид, int((у != если).sum()), n))

    # --- standard_normal
    р = наш(сид)
    н = буфер(n)
    б.rng_fill_normal(р, н.ctypes.data, n, 0.0, 1.0)
    б.rng_free(р)
    если = np.random.Generator(np.random.PCG64(сид)).standard_normal(n)
    if not np.array_equal(н, если):
        плохо.append('normal сид %d: %d/%d' % (сид, int((н != если).sum()), n))

    # --- integers
    for (lo, hi) in ((0, 100), (0, 7), (5, 1000), (0, 2 ** 31), (-50, 50), (0, 2 ** 33)):
        р = наш(сид)
        ц = буфер(n, np.int64)
        б.rng_fill_integers(р, ц.ctypes.data, n, lo, hi)
        б.rng_free(р)
        если = np.random.Generator(np.random.PCG64(сид)).integers(lo, hi, n).astype(np.int64)
        if not np.array_equal(ц, если):
            плохо.append('integers(%d,%d) сид %d: %d/%d' % (lo, hi, сид, int((ц != если).sum()), n))

    # --- spawn_key: SeedSequence(сид, spawn_key=(1,))
    нп6 = np.random.default_rng(np.random.SeedSequence(сид, spawn_key=(1,)))
    р2 = наш(сид, [1])
    д2 = буфер(200)
    б.rng_fill_double(р2, д2.ctypes.data, 200)
    б.rng_free(р2)
    если = нп6.random(200)
    if not np.array_equal(д2, если):
        плохо.append('spawn_key (1,) сид %d: %d/200' % (сид, int((д2 != если).sum())))

    # --- spawn_key (0,) — первый ребёнок из spawn(1)
    нп7 = np.random.SeedSequence(сид).spawn(1)[0]
    р3 = наш(сид, [0])
    д3 = буфер(200)
    б.rng_fill_double(р3, д3.ctypes.data, 200)
    б.rng_free(р3)
    если = np.random.Generator(np.random.PCG64(нп7)).random(200)
    if not np.array_equal(д3, если):
        плохо.append('spawn(1)[0] сид %d: %d/200' % (сид, int((д3 != если).sum())))

print('сидов: %d · методов: 9 · чисел на метод: 3000 + integers×6' % len(СИДЫ))
if плохо:
    print('РАСХОДИТСЯ:')
    for п in плохо:
        print('  ', п)
    sys.exit(1)
print('RNG побитово совпал с numpy ✓ (raw, random, uniform, normal, integers×6, spawn_key, spawn)')
