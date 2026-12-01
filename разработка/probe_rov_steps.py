# -*- coding: utf-8 -*-
"""Пошаговая сверка ровняния: _коробка трижды по V*есть и вес, множитель.

    python probe_rov_steps.py 1
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б.box_triple_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                             ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]
б.scratch_len.argtypes = [ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]
б.scratch_len.restype = ctypes.c_size_t
б.box_one_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                          ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]

sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))
from кисть import числа, укладка                                 # noqa: E402

данные = np.load(os.path.join(ЗДЕСЬ, 'out', 'rovnyat_full.npz'))
i = int(sys.argv[1]) if len(sys.argv) > 1 else 1
V = np.ascontiguousarray(данные['V_%d' % i], np.float64)
W = float(данные['W%d' % i])
тау = float(данные['тау_%d' % i])
рядом = данные['рядом_%d' % i] if 'рядом_%d' % i in данные else None
тр = данные['трогает_%d' % i] if 'трогает_%d' % i in данные else None
сл = данные['след_%d' % i] if 'след_%d' % i in данные else None
эт_V2 = данные['V2_%d' % i]
h, w = V.shape

r = max(2, int(round(числа._РОВНО * W)))
nn = max(2, int(round(числа._РОВНО_ЩЕЛЬ * W)))
своя = V > 0.69 * тау
есть = укладка._мениск(своя, 0.5 * nn)
дыры = укладка._дыры(есть, max(числа._РОВНО * W, числа._МЕНИСК[1]))
if дыры is not None:
    есть |= дыры
if рядом is not None and сл is not None:
    чужая = (рядом > 0.69 * тау) & (сл > 0.5)
    щ = укладка._шов(своя, чужая, тр > числа._МЕНИСК[2], сл > числа._МЕНИСК[2], W)
    if щ is not None:
        есть |= щ
есть_f = есть.astype(np.float64)

# numpy трижды
def трижды(a):
    return укладка._коробка(укладка._коробка(укладка._коробка(a, r), r), r)

nп_вес = np.maximum(трижды(есть_f), 1e-6)
nп_т = трижды(V * есть_f)
nп_v2 = V + (nп_т / nп_вес - V) * есть_f * float(данные['доля_%d' % i])
nп_мно = (V * есть_f).sum() / max((nп_v2 * есть_f).sum(), 1e-12)
nп_v2 = np.where(есть_f > 0.0, nп_v2 * nп_мно, V)


# наши ядра
def наш_три(src, r):
    src = np.ascontiguousarray(src, np.float64)
    out = np.empty(src.shape, np.float64)
    с = np.empty(int(б.scratch_len(src.shape[0], src.shape[1], r)), np.float64)
    б.box_triple_f64(src.ctypes.data, out.ctypes.data, с.ctypes.data, src.shape[0], src.shape[1], r)
    return out


наш_вес_б = наш_три(есть_f, r)
наш_т = наш_три(V * есть_f, r)
наш_v2 = V + (наш_т / np.maximum(наш_вес_б, 1e-6) - V) * есть_f * float(данные['доля_%d' % i])
наш_мно = (V * есть_f).sum() / max((наш_v2 * есть_f).sum(), 1e-12)
наш_v2 = np.where(есть_f > 0.0, наш_v2 * наш_мно, V)

print('ветка:', 'рядом' if рядом is not None else 'одна', 'W', W, 'r', r, 'nn', nn)
print('есть', int(есть_f.sum()))
print('трижды(есть): numpy==rust', np.array_equal(nп_вес.view(np.uint64), np.maximum(наш_вес_б, 1e-6).view(np.uint64)))
print('трижды(V*есть): numpy==rust', np.array_equal(nп_т.view(np.uint64), наш_т.view(np.uint64)))
print('V2 до множителя: numpy==rust', np.array_equal(nп_v2.view(np.uint64), наш_v2.view(np.uint64)))
print('  (наш V2==эталон)', np.array_equal(наш_v2.view(np.uint64), эт_V2.view(np.uint64)))
print('  (numpy V2==эталон)', np.array_equal(nп_v2.view(np.uint64), эт_V2.view(np.uint64)))
if not np.array_equal(nп_v2.view(np.uint64), эт_V2.view(np.uint64)):
    d = nп_v2.view(np.uint64) != эт_V2.view(np.uint64)
    print('   число расхождений numpy V2 vs эталон:', int(d.sum()))
