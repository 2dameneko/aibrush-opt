# -*- coding: utf-8 -*-
"""Замер blur121/splat9: последовательно vs параллельно (на реальных размерах движка)."""

import ctypes
import os
import time

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б.blur121_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                          ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]
б.blur121_par_f64.argtypes = б.blur121_f64.argtypes + [ctypes.c_size_t]
б.splat_scratch_len.argtypes = [ctypes.c_size_t] * 3
б.splat_scratch_len.restype = ctypes.c_size_t
б.splat9_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
                         ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p,
                         ctypes.c_void_p]
б.splat9_par_f64.argtypes = б.splat9_f64.argtypes + [ctypes.c_size_t]

Я = 16
г = np.random.default_rng(0)

# --- blur121: 200x300, 2 прохода
h, w, раз = 400, 600, 3
a = np.ascontiguousarray(г.uniform(0, 1, (h, w)))
o = np.empty((h, w)); b = np.empty((h, w)); c = np.empty((h, w))
for _ in range(3):
    б.blur121_f64(a.ctypes.data, o.ctypes.data, b.ctypes.data, c.ctypes.data, h, w, раз)
t0 = time.perf_counter()
for _ in range(20):
    б.blur121_f64(a.ctypes.data, o.ctypes.data, b.ctypes.data, c.ctypes.data, h, w, раз)
t1 = time.perf_counter()
б.blur121_par_f64(a.ctypes.data, o.ctypes.data, b.ctypes.data, c.ctypes.data, h, w, раз, Я)
t0p = time.perf_counter()
for _ in range(20):
    б.blur121_par_f64(a.ctypes.data, o.ctypes.data, b.ctypes.data, c.ctypes.data, h, w, раз, Я)
t1p = time.perf_counter()
print('blur121 %dx%d ×%d: посл %.1f мс · пар(%d) %.1f мс · ×%.2f' % (
    h, w, раз, (t1 - t0) * 50, Я, (t1p - t0p) * 50, (t1 - t0) / (t1p - t0p)))

# --- splat9: реальные размеры движка (сетка 70x52, k=8, n=2000)
for (bw, bh, n, k) in ((70, 52, 2000, 8), (200, 150, 4000, 8), (400, 160, 5000, 8)):
    xs = np.ascontiguousarray(г.uniform(0, 1, n)); ys = np.ascontiguousarray(г.uniform(0, 1, n))
    wei = np.ascontiguousarray(г.uniform(0, 1, (n, k)))
    m = int(б.splat_scratch_len(bw, bh, k))
    с1 = np.empty(m); out = np.empty((k, bh, bw))
    for _ in range(3):
        б.splat9_f64(xs.ctypes.data, ys.ctypes.data, n, bw, bh, wei.ctypes.data, k,
                     out.ctypes.data, с1.ctypes.data)
    t0 = time.perf_counter()
    for _ in range(20):
        б.splat9_f64(xs.ctypes.data, ys.ctypes.data, n, bw, bh, wei.ctypes.data, k,
                     out.ctypes.data, с1.ctypes.data)
    t1 = time.perf_counter()
    б.splat9_par_f64(xs.ctypes.data, ys.ctypes.data, n, bw, bh, wei.ctypes.data, k,
                     out.ctypes.data, с1.ctypes.data, Я)
    t0p = time.perf_counter()
    for _ in range(20):
        б.splat9_par_f64(xs.ctypes.data, ys.ctypes.data, n, bw, bh, wei.ctypes.data, k,
                         out.ctypes.data, с1.ctypes.data, Я)
    t1p = time.perf_counter()
    print('splat9 %dx%d n=%d k=%d: посл %.2f мс · пар(%d) %.2f мс · ×%.2f' % (
        bw, bh, n, k, (t1 - t0) * 50, Я, (t1p - t0p) * 50, (t1 - t0) / (t1p - t0p)))
