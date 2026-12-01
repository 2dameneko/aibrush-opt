# -*- coding: utf-8 -*-
"""Размеры записей снимка `_сплошь` — чтобы найти, что не так с указателями."""

import os

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
д = np.load(os.path.join(ЗДЕСЬ, 'out', 'spolsh_dump.npz'))
i = 0
while 'xs_%d' % i in д:
    xs = д['xs_%d' % i]
    ys = д['ys_%d' % i]
    ii = д['ii_%d' % i]
    jj = д['jj_%d' % i]
    X = д['X_%d' % i]
    D = д['D_%d' % i]
    K = int(д['k_%d' % i])
    веса = [д['веса_%d_%d' % (i, c)] for c in range(K)]
    эта = д['xs2_%d' % i]
    print('#%d xs=%s ys=%s ii=%s jj=%s X=%s D=%s K=%d веса=%s → ответ %s'
          % (i, xs.shape, ys.shape, ii.shape, jj.shape, X.shape, D.shape, K,
             [w.shape for w in веса], эта.shape))
    i += 1
    if i > 4:
        break