# -*- coding: utf-8 -*-
"""Точная сверка шовного пигмента на пикселе (#18): в_кс/из_кс numpy против Rust-ядра.

    python probe_seam_pix.py
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б.mm_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                     ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]
б.ks_in_f64.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
                        ctypes.c_double, ctypes.c_double, ctypes.c_void_p]
б.ks_mid_f64.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
                         ctypes.c_double, ctypes.c_void_p]
б.clip_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_double,
                       ctypes.c_double]
б.box_one_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                          ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]
б.box_channels_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                               ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]
б.scratch_len.argtypes = [ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]
б.scratch_len.restype = ctypes.c_size_t

sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))
from кисть import краска, числа, укладка                        # noqa: E402

БАЗ_Т = np.ascontiguousarray(краска.БАЗИС.T)
ОБР_Т = np.ascontiguousarray(краска.ОБРАТНО.T)
данные = np.load(os.path.join(ЗДЕСЬ, 'out', 'rovnyat_full.npz'))

i = 18
V = данные['V_%d' % i]
ц_исх = данные['ц_%d' % i]
W = float(данные['W%d' % i])
доля = float(данные['доля_%d' % i])
тау = float(данные['тау_%d' % i])
рядом = данные['рядом_%d' % i]
цр = данные['ц_рядом_%d' % i]
тр = данные['трогает_%d' % i]
сл = данные['след_%d' % i]
эт_V2 = данные['V2_%d' % i]
эт_ц = данные['ц_после_%d' % i]

nn = max(2, int(round(числа._РОВНО_ЩЕЛЬ * W)))
своя = V > 0.69 * тау
есть = укладка._мениск(своя, 0.5 * nn)
дыры = укладка._дыры(есть, max(числа._РОВНО * W, числа._МЕНИСК[1]))
if дыры is not None:
    есть |= дыры
чужая = (рядом > 0.69 * тау) & (сл > 0.5)
щ = укладка._шов(своя, чужая, тр > числа._МЕНИСК[2], сл > числа._МЕНИСК[2], W)
if щ is not None:
    nn = max(nn, int(np.ceil(max(числа._МЕНИСК[0] * W, числа._МЕНИСК[1]))))
кадр = укладка._рамка(щ, nn)


def яд_в_кс(rgb):
    rgb = np.ascontiguousarray(rgb, np.float64)
    n = rgb.shape[0]
    заж = np.empty((n, 3), np.float64)
    б.clip_f64(rgb.ctypes.data, заж.ctypes.data, заж.size, 0.0, 1.0)
    m = np.empty((n, 12), np.float64)
    б.mm_f64(заж.ctypes.data, БАЗ_Т.ctypes.data, m.ctypes.data, n, 3, 12, 2)
    out = np.empty((n, 24), np.float64)
    б.ks_in_f64(m.ctypes.data, n, 12, краска._ПОЛ, краска._ПОТОЛОК, краска._РАССЕЯНИЕ0,
                out.ctypes.data)
    return out


def яд_из_кс(кс):
    кс = np.ascontiguousarray(кс, np.float64)
    n = кс.shape[0]
    x = np.empty((n, 12), np.float64)
    б.ks_mid_f64(кс.ctypes.data, n, 12, краска._ПОЛ, краска._ПОТОЛОК, x.ctypes.data)
    m = np.empty((n, 3), np.float64)
    б.mm_f64(x.ctypes.data, ОБР_Т.ctypes.data, m.ctypes.data, n, 12, 3, 2)
    out = np.empty((n, 3), np.float64)
    б.clip_f64(m.ctypes.data, out.ctypes.data, out.size, 0.0, 1.0)
    return out


в_с = эт_V2[кадр] * своя[кадр]
в_ч = рядом[кадр] * чужая[кадр]
mс = укладка._коробка(в_с, nn)
mч = укладка._коробка(в_ч, nn)
цс = укладка._коробка_цвет(np.moveaxis(ц_исх[кадр] * в_с[..., None], -1, 0), nn)
цч = укладка._коробка_цвет(np.moveaxis(цр[кадр] * в_ч[..., None], -1, 0), nn)

# наш эквивалент на полном кадре (проверены выше ✓)
нmс = np.empty(mс.shape, np.float64)
нmч = np.empty(mч.shape, np.float64)
с_мс = np.empty(int(б.scratch_len(mс.shape[0], mс.shape[1], nn)), np.float64)


def яд_один(src, r):
    src = np.ascontiguousarray(src, np.float64)
    out = np.empty(src.shape, np.float64)
    с = np.empty(int(б.scratch_len(src.shape[0], src.shape[1], r)), np.float64)
    б.box_one_f64(src.ctypes.data, out.ctypes.data, с.ctypes.data, src.shape[0], src.shape[1], r)
    return out


нцс = np.empty(цс.shape, np.float64)
нцч = np.empty(цч.shape, np.float64)


def яд_цвет(src, r):
    src = np.ascontiguousarray(src, np.float64)
    c, h, w = src.shape
    out = np.empty((c, h, w), np.float64)
    с = np.empty(int(б.scratch_len(h, w, r)), np.float64)
    б.box_channels_f64(src.ctypes.data, out.ctypes.data, с.ctypes.data, c, h, w, r)
    return out


нmс = яд_один(в_с, nn)
нmч = яд_один(в_ч, nn)
нцс = яд_цвет(np.moveaxis(ц_исх[кадр] * в_с[..., None], -1, 0), nn)
нцч = яд_цвет(np.moveaxis(цр[кадр] * в_ч[..., None], -1, 0), nn)

y, x = 127, 68
py, px = y - кадр[0].start, x - кадр[1].start
ms = mс[py, px]
mc = mч[py, px]
rg_с = np.array([нцс[j, py, px] for j in range(3)]) / np.maximum(ms, 1e-9)
rg_ч = np.array([нцч[j, py, px] for j in range(3)]) / np.maximum(mc, 1e-9)

# numpy путь
в_с_нп = краска.в_кс(rg_с[None, :])
в_ч_нп = краска.в_кс(rg_ч[None, :])
см_нп = (в_с_нп * ms + в_ч_нп * mc) / np.maximum(ms + mc, 1e-9)
ц_нп = краска.из_кс(см_нп)[0]

# Rust путь
в_с_я = яд_в_кс(rg_с[None, :])
в_ч_я = яд_в_кс(rg_ч[None, :])
см_я = (в_с_я * ms + в_ч_я * mc) / np.maximum(ms + mc, 1e-9)
ц_я = яд_из_кс(см_я)[0]

print('ms=%.20f mc=%.20f' % (ms, mc))
print('в_кс(с): numpy==rust', np.array_equal(в_с_нп.view(np.uint64), в_с_я.view(np.uint64)))
print('в_кс(ч): numpy==rust', np.array_equal(в_ч_нп.view(np.uint64), в_ч_я.view(np.uint64)))
print('смесь:   numpy==rust', np.array_equal(см_нп.view(np.uint64), см_я.view(np.uint64)))
print('из_кс:   numpy==rust', np.array_equal(ц_нп.view(np.uint64), ц_я.view(np.uint64)))
print('ц numpy %.20f %.20f %.20f' % tuple(ц_нп))
print('ц rust  %.20f %.20f %.20f' % tuple(ц_я))
print('эталон  %.20f %.20f %.20f' % tuple(эт_ц[y, x, :]))
