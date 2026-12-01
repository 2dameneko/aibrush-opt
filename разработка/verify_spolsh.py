# -*- coding: utf-8 -*-
"""Побитовая сверка `spolsh_f64` с движком на НАСТОЯЩИХ вызовах (`dump_spolsh.py`).

    python verify_spolsh.py
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б.spolsh_f64.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
    ctypes.c_double, ctypes.c_double, ctypes.c_size_t, ctypes.c_void_p,
]
б.spolsh_f64.restype = ctypes.c_int

sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))
from кисть import числа                                       # noqa: E402

данные = np.load(os.path.join(ЗДЕСЬ, 'out', 'spolsh_dump.npz'))
вызовов = 0
плохо = 0
i = 0
while 'xs_%d' % i in данные:
    xs = np.ascontiguousarray(данные['xs_%d' % i], np.float64)
    ys = np.ascontiguousarray(данные['ys_%d' % i], np.float64)
    K = int(данные['k_%d' % i])
    веса = [np.ascontiguousarray(данные['веса_%d_%d' % (i, c)], np.float64) for c in range(K)]
    X = np.ascontiguousarray(данные['X_%d' % i], np.float64)
    Y = np.ascontiguousarray(данные['Y_%d' % i], np.float64)
    D = np.ascontiguousarray(данные['D_%d' % i], np.float64)
    ii = np.ascontiguousarray(данные['ii_%d' % i], np.int64)
    jj = np.ascontiguousarray(данные['jj_%d' % i], np.int64)
    эталон_xs = данные['xs2_%d' % i]
    эталон_ys = данные['ys2_%d' % i]
    эталон_веса = [данные['веса2_%d_%d' % (i, c)] for c in range(K)]

    nx = xs.size
    n0 = ii.size
    n_str, nm = X.shape
    # ёмкость — ровно по нужде: отсчёт делится на ceil(путь/шаг) частей, добавлений Σ(k−1)
    пред = np.maximum(ii - 1, 0)
    шёл = (ii > 0) & (D[пред, jj] > 0.0)
    dx = np.where(шёл, X[ii, jj] - X[пред, jj], 0.0)
    dy = np.where(шёл, Y[ii, jj] - Y[пред, jj], 0.0)
    гип = np.hypot(dx, dy)
    к_дел = np.where(гип > float(числа._СПЛОШЬ[0]), np.ceil(гип / float(числа._СПЛОШЬ[1])), 1.0)
    всего_наиб = nx + int((к_дел - 1.0).sum())
    x_o = np.zeros(всего_наиб, np.float64)
    y_o = np.zeros(всего_наиб, np.float64)
    вх_w = (ctypes.c_void_p * K)(*[w.ctypes.data for w in веса])
    w_o = [np.zeros(всего_наиб, np.float64) for _ in range(K)]
    вых_w = (ctypes.c_void_p * K)(*[w.ctypes.data for w in w_o])
    out_len = ctypes.c_size_t(0)
    код = б.spolsh_f64(xs.ctypes.data, ys.ctypes.data, вх_w,
                       x_o.ctypes.data, y_o.ctypes.data, вых_w, K,
                       X.ctypes.data, Y.ctypes.data, D.ctypes.data,
                       ii.ctypes.data, jj.ctypes.data,
                       n0, nx, n_str, nm,
                       float(числа._СПЛОШЬ[0]), float(числа._СПЛОШЬ[1]),
                       всего_наиб, ctypes.byref(out_len))
    вызовов += 1
    стало = int(out_len.value)
    ок_x = (стало == эталон_xs.size
            and np.array_equal(x_o[:стало].view(np.uint64), эталон_xs.view(np.uint64)))
    ок_y = (стало == эталон_ys.size
            and np.array_equal(y_o[:стало].view(np.uint64), эталон_ys.view(np.uint64)))
    ок_w = (стало == эталон_веса[0].size
            and all(np.array_equal(w_o[c][:стало].view(np.uint64),
                                   эталон_веса[c].view(np.uint64)) for c in range(K)))
    ок = ок_x and ок_y and ок_w
    if not ок:
        плохо += 1
        if плохо <= 4:
            print('!! #%d n0=%d nx=%d стало %d/%d · xs %s · ys %s · веса %s'
                  % (i, n0, nx, стало, эталон_xs.size, ок_x, ок_y, ок_w))
            if not ок_x and стало == эталон_xs.size:
                print('   xs расхождений:',
                      int((x_o[:стало].view(np.uint64) != эталон_xs.view(np.uint64)).sum()),
                      '/', эталон_xs.size)
    i += 1

print('\n_сплошь — сверка с оригиналом:')
print('   вызовов %d · несовпало %d %s' % (вызовов, плохо, '✓' if плохо == 0 else '✗'))

# --------------------------------------------------------- стресс: дым от большого шага
# Отсчёт за шаг уходит далеко — делится на много частей, выхлоп длиннее входов (naивный буфер
# `nx + n0` писал за конец кучи). Сверяем ядро с numpy-оригиналом на синтетике.
from кисть import укладка                                      # noqa: E402

rng = np.random.default_rng(5)
плохо2 = 0
проб = 0
for n0 in (7, 50, 500):
    for скачок in (1.0, 3.0, 12.0, 60.0):
        n_str, nm = n0 + 2, 13
        X = np.cumsum(rng.random((n_str, nm)) * скачок, 0)
        Y = np.cumsum(rng.random((n_str, nm)) * скачок, 0)
        D = (rng.random((n_str, nm)) > 0.05).astype(np.float64)
        ii = np.arange(1, n0 + 1, dtype=np.int64)
        jj = rng.integers(0, nm, n0).astype(np.int64)
        xs = rng.random(n0) * 100; ys = rng.random(n0) * 100
        K = 3
        веса = [rng.random(n0) * 0.3 for _ in range(K)]
        эт = укладка._сплошь(xs.copy(), ys.copy(), [w.copy() for w in веса], X, Y, D, ii, jj)
        эталон = (np.asarray(эт[0]), np.asarray(эт[1]), [np.asarray(w) for w in эт[2]])
        пред = np.maximum(ii - 1, 0)
        шёл = (ii > 0) & (D[пред, jj] > 0.0)
        гип = np.hypot(np.where(шёл, X[ii, jj] - X[пред, jj], 0.0),
                       np.where(шёл, Y[ii, jj] - Y[пред, jj], 0.0))
        к_дел = np.where(гип > float(числа._СПЛОШЬ[0]),
                         np.ceil(гип / float(числа._СПЛОШЬ[1])), 1.0)
        вместимость = xs.size + int((к_дел - 1.0).sum())
        x_o = np.zeros(вместимость); y_o = np.zeros(вместимость)
        w_o = [np.zeros(вместимость) for _ in range(K)]
        вх_w = (ctypes.c_void_p * K)(*[np.ascontiguousarray(w).ctypes.data for w in веса])
        вых_w = (ctypes.c_void_p * K)(*[w.ctypes.data for w in w_o])
        out_len = ctypes.c_size_t(0)
        код = б.spolsh_f64(np.ascontiguousarray(xs).ctypes.data, np.ascontiguousarray(ys).ctypes.data, вх_w,
                           x_o.ctypes.data, y_o.ctypes.data, вых_w, K,
                           X.ctypes.data, Y.ctypes.data, D.ctypes.data,
                           ii.ctypes.data, jj.ctypes.data,
                           n0, xs.size, n_str, nm,
                           float(числа._СПЛОШЬ[0]), float(числа._СПЛОШЬ[1]),
                           вместимость, ctypes.byref(out_len))
        стало = int(out_len.value)
        ок = (стало == эталон[0].size
              and np.array_equal(x_o[:стало].view(np.uint64), эталон[0].view(np.uint64))
              and np.array_equal(y_o[:стало].view(np.uint64), эталон[1].view(np.uint64))
              and all(np.array_equal(w_o[c][:стало].view(np.uint64), эталон[2][c].view(np.uint64))
                      for c in range(K)))
        проб += 1
        if not ок:
            плохо2 += 1
            print('   !! n0=%d скачок=%.1f · стало %d/%d · код %d' % (
                n0, скачок, стало, эталон[0].size, код))
print('стресс (выхлоп длиннее входов): %d · несовпало %d %s' % (
    проб, плохо2, '✓' if плохо2 == 0 else '✗'))
sys.exit(1 if (плохо or плохо2) else 0)