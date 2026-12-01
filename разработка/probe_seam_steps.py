# -*- coding: utf-8 -*-
"""Шовный блок `_ровнять` по шагам: сверка m_с/m_ч/ц_с/ц_ч/смесь/из_кс с numpy.

Считаем numpy-транскрипцию и наш Rust для #18 — на пикселе (127,68), где один ULP.
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б.box_one_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                          ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]
б.scratch_len.argtypes = [ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]
б.scratch_len.restype = ctypes.c_size_t
б.mm_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                     ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]
б.ks_in_f64.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
                        ctypes.c_double, ctypes.c_double, ctypes.c_void_p]
б.ks_mid_f64.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
                         ctypes.c_double, ctypes.c_void_p]
б.clip_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_double,
                       ctypes.c_double]
б.box_channels_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                               ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]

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

r = max(2, int(round(числа._РОВНО * W)))
nn = max(2, int(round(числа._РОВНО_ЩЕЛЬ * W)))
своя = V > 0.69 * тау
есть = укладка._мениск(своя, 0.5 * nn)
дыры = укладка._дыры(есть, max(числа._РОВНО * W, числа._МЕНИСК[1]))
if дыры is not None:
    есть |= дыры
чужая = (рядом > 0.69 * тау) & (сл > 0.5)
щ = укладка._шов(своя, чужая, тр > числа._МЕНИСК[2], сл > числа._МЕНИСК[2], W)
if щ is not None:
    есть |= щ
    nn = max(nn, int(np.ceil(max(числа._МЕНИСК[0] * W, числа._МЕНИСК[1]))))

# numpy-шовный блок (по оригинала)
кадр = укладка._рамка(щ, nn)
в_с = эт_V2[кадр] * своя[кадр]
в_ч = рядом[кадр] * чужая[кадр]
m_с = укладка._коробка(в_с, nn)[щ[кадр]][:, None]
m_ч = укладка._коробка(в_ч, nn)[щ[кадр]][:, None]
ц_с = укладка._коробка_цвет(np.moveaxis(ц_исх[кадр] * в_с[..., None], -1, 0), nn)[:, щ[кадр]].T / \
    np.maximum(m_с, 1e-9)
ц_ч = укладка._коробка_цвет(np.moveaxis(цр[кадр] * в_ч[..., None], -1, 0), nn)[:, щ[кадр]].T / \
    np.maximum(m_ч, 1e-9)

# наш Rust тех же шагов
def наш_box_один(src, r):
    src = np.ascontiguousarray(src, np.float64)
    out = np.empty(src.shape, np.float64)
    с = np.empty(int(б.scratch_len(src.shape[0], src.shape[1], r)), np.float64)
    б.box_one_f64(src.ctypes.data, out.ctypes.data, с.ctypes.data, src.shape[0], src.shape[1], r)
    return out


def наш_box_цвет(src, r):
    src = np.ascontiguousarray(src, np.float64)
    c, h, w = src.shape
    out = np.empty((c, h, w), np.float64)
    с = np.empty(int(б.scratch_len(h, w, r)), np.float64)
    б.box_channels_f64(src.ctypes.data, out.ctypes.data, с.ctypes.data, c, h, w, r)
    return out


def сверка(имя, н, э):
    ок = np.array_equal(н.view(np.uint64), э.view(np.uint64))
    print('%-12s %s %s' % (имя, '✓' if ок else '✗',
                           '' if ок else '· %d/%d' % (int((н.view(np.uint64) != э.view(np.uint64)).sum()), э.size)))
    return ок


нm_с = наш_box_один(в_с, nn)
сверка('m_с', нm_с, укладка._коробка(в_с, nn))
нm_ч = наш_box_один(в_ч, nn)
сверка('m_ч', нm_ч, укладка._коробка(в_ч, nn))

нцс = наш_box_цвет(np.moveaxis(ц_исх[кадр] * в_с[..., None], -1, 0), nn)
сверка('цвет_с', нцс, укладка._коробка_цвет(np.moveaxis(ц_исх[кадр] * в_с[..., None], -1, 0), nn))
нцч = наш_box_цвет(np.moveaxis(цр[кадр] * в_ч[..., None], -1, 0), nn)
сверка('цвет_ч', нцч, укладка._коробка_цвет(np.moveaxis(цр[кадр] * в_ч[..., None], -1, 0), nn))

# сравним конкретный пиксель (127,68)
y, x = 127, 68
лок = (y - кадр[0].start, x - кадр[1].start)
print('кадр', кадр, 'лок', лок)
