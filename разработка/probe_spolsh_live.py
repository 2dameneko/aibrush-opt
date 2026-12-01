# -*- coding: utf-8 -*-
"""Диагностика живого вызова `_сплошь`: strides X/Y/D/xs/ys (Rust ждёт C-порядок).

    python probe_spolsh_live.py
"""

import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(ЗДЕСЬ)), 'движок'))

import paint_copy2 as pc                                      # noqa: E402
from кисть import укладка                                     # noqa: E402

Записи = []
Лим = 6


def обёртка(родная):
    def сплошь(xs, ys, веса, X, Y, D, ii, jj):
        if len(Записи) < Лим:
            Записи.append({
                'xs_c': bool(xs.flags['C_CONTIGUOUS']), 'ys_c': bool(ys.flags['C_CONTIGUOUS']),
                'X_c': bool(X.flags['C_CONTIGUOUS']), 'X_stride': X.strides,
                'Y_c': bool(Y.flags['C_CONTIGUOUS']), 'D_c': bool(D.flags['C_CONTIGUOUS']),
                'X_shape': X.shape, 'ii_c': bool(ii.flags['C_CONTIGUOUS']),
                'ii_shape': ii.shape, 'jj_shape': jj.shape,
                'ii_max': int(ii.max()), 'jj_max': int(jj.max()),
                'X_min': None, 'веса_c': [bool(w.flags['C_CONTIGUOUS']) for w in веса],
            })
        return родная(xs, ys, веса, X, Y, D, ii, jj)
    return сплошь


def main():
    родная = укладка._сплошь
    укладка._сплошь = обёртка(родная)
    sys.argv = ['paint_copy2.py', '--src', r'E:\Neural\photocraft\work\733\733_matte_final.png',
                '--out', os.path.join(ЗДЕСЬ, '_dump_sp'), '--side', '700', '--seed', '5',
                '--stages', '1234', '--fast']
    pc.main()
    укладка._сплошь = родная
    for i, з in enumerate(Записи):
        print('#%d xs_c=%s ys_c=%s X_c=%s X_stride=%s X_shape=%s Y_c=%s D_c=%s ii_c=%s ii_max=%d jj_max=%d'
              % (i, з['xs_c'], з['ys_c'], з['X_c'], з['X_stride'], з['X_shape'], з['Y_c'], з['D_c'],
                 з['ii_c'], з['ii_max'], з['jj_max']))


if __name__ == '__main__':
    main()
