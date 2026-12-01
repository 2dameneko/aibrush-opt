# -*- coding: utf-8 -*-
"""Сверка компонент `_ровнять`: в_кс/из_кс (BLAS+FMA), _коробка дважды, _коробка_цвет дважды.

    python probe_vks.py
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б.mm_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                     ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]
б.ks_in_f64.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
                        ctypes.c_double, ctypes.c_double, ctypes.c_void_p]
б.ks_mid_f64.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
                         ctypes.c_double, ctypes.c_void_p]
б.clip_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_double,
                       ctypes.c_double]
б.box_one_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                          ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]
б.scratch_len.argtypes = [ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]
б.scratch_len.restype = ctypes.c_size_t
б.box_channels_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                              ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]

sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))
from кисть import краска                                       # noqa: E402
from кисть import укладка                                      # noqa: E402

БАЗ_Т = np.ascontiguousarray(краска.БАЗИС.T)
ОБР_Т = np.ascontiguousarray(краска.ОБРАТНО.T)

данные = np.load(os.path.join(ЗДЕСЬ, 'out', 'rovnyat_full.npz'))
цв = данные['ц_0']                                            # (H,W,3)
H, W3, _ = цв.shape
rgb = np.ascontiguousarray(цв.reshape(-1, 3))


def наш_в_кс(rgb):
    rgba = np.ascontiguousarray(rgb, np.float64)
    n = rgba.shape[0]
    заж = np.empty((n, 3), np.float64)
    б.clip_f64(rgba.ctypes.data, заж.ctypes.data, заж.size, 0.0, 1.0)
    m = np.empty((n, 12), np.float64)
    б.mm_f64(заж.ctypes.data, БАЗ_Т.ctypes.data, m.ctypes.data, n, 3, 12, 2)
    out = np.empty((n, 24), np.float64)
    б.ks_in_f64(m.ctypes.data, n, 12, краска._ПОЛ, краска._ПОТОЛОК, краска._РАССЕЯНИЕ0,
                out.ctypes.data)
    return out


def наш_из_кс(кс):
    кс = np.ascontiguousarray(кс, np.float64)
    n = кс.shape[0]
    x = np.empty((n, 12), np.float64)
    б.ks_mid_f64(кс.ctypes.data, n, 12, краска._ПОЛ, краска._ПОТОЛОК, x.ctypes.data)
    m = np.empty((n, 3), np.float64)
    б.mm_f64(x.ctypes.data, ОБР_Т.ctypes.data, m.ctypes.data, n, 12, 3, 2)
    out = np.empty((n, 3), np.float64)
    б.clip_f64(m.ctypes.data, out.ctypes.data, out.size, 0.0, 1.0)
    return out


def наш_box_два(src, r):
    h, w = src.shape
    src = np.ascontiguousarray(src, np.float64)
    a = np.empty((h, w), np.float64)
    с = np.empty(int(б.scratch_len(h, w, r)), np.float64)
    б.box_one_f64(src.ctypes.data, a.ctypes.data, с.ctypes.data, h, w, r)
    out = np.empty((h, w), np.float64)
    б.box_one_f64(a.ctypes.data, out.ctypes.data, с.ctypes.data, h, w, r)
    return out


def наш_box_цвет_два(src, r):
    c, h, w = src.shape
    src = np.ascontiguousarray(src, np.float64)
    a = np.empty((c, h, w), np.float64)
    с = np.empty(int(б.scratch_len(h, w, r)), np.float64)
    б.box_channels_f64(src.ctypes.data, a.ctypes.data, с.ctypes.data, c, h, w, r)
    out = np.empty((c, h, w), np.float64)
    б.box_channels_f64(a.ctypes.data, out.ctypes.data, с.ctypes.data, c, h, w, r)
    return out


def сверка(имя, наш, эталон):
    ок = (наш.shape == эталон.shape
          and np.array_equal(наш.view(np.uint64), эталон.view(np.uint64)))
    if not ок:
        d = int((наш.view(np.uint64) != эталон.view(np.uint64)).sum())
        print('%-18s ✗ %d/%d' % (имя, d, эталон.size))
    else:
        print('%-18s ✓' % имя)
    return ок


# --- в_кс / из_кс
этал_в = краска.в_кс(rgb)
сверка('в_кс', наш_в_кс(rgb), этал_в)
сверка('из_кс', наш_из_кс(этал_в.copy()), краска.из_кс(этал_в))

# --- _коробка дважды
V = данные['V_0']
rц = 2
сверка('_коробка дважды', наш_box_два(V, rц), укладка._коробка(укладка._коробка(V, rц), rц))

# --- _коробка_цвет дважды (24 канала — как кс в _ровнять)
к = этал_в.reshape(H, W3, 24).transpose(2, 0, 1).copy()
сверка('_коробка_цвет дважды', наш_box_цвет_два(к, rц),
       укладка._коробка_цвет(укладка._коробка_цвет(к, rц), rц))
