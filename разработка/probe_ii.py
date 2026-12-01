# -*- coding: utf-8 -*-
"""Диагностика: ii/jj в снимке `_сплошь` — какие границы, чтобы понять панику."""

import os

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
д = np.load(os.path.join(ЗДЕСЬ, 'out', 'spolsh_dump.npz'))
i = 0
while 'xs_%d' % i in д:
    ii = д['ii_%d' % i]
    jj = д['jj_%d' % i]
    X = д['X_%d' % i]
    D = д['D_%d' % i]
    n_str, nm = X.shape
    print('#%d ii∈[%d,%d] jj∈[%d,%d] X=%s D=%s · ii·nm+jj max=%d (размер %d)'
          % (i, ii.min(), ii.max(), jj.min(), jj.max(), X.shape, D.shape,
             int(ii.max()) * nm + int(jj.max()), n_str * nm))
    i += 1
    if i > 5:
        break
