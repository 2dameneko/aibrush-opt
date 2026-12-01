# -*- coding: utf-8 -*-
"""Флаги и типы ii/jj/X/Y/D на первых живых вызовах `_сплошь` — почему ядро не берёт."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'движок'))

import numpy as np
import native

import paint_copy2 as pc
from кисть import укладка

Записи = []
Лим = 5


def обёртка(родная):
    def сплошь(xs, ys, веса, X, Y, D, ii, jj):
        if len(Записи) < Лим:
            Записи.append({
                'ii': (ii.dtype, ii.flags['C_CONTIGUOUS'], ii.shape, ii.strides),
                'jj': (jj.dtype, jj.flags['C_CONTIGUOUS'], jj.shape, jj.strides),
                'X': (X.dtype, X.flags['C_CONTIGUOUS'], X.shape, X.strides),
                'Y': (Y.dtype, Y.flags['C_CONTIGUOUS'], Y.shape, Y.strides),
                'D': (D.dtype, D.flags['C_CONTIGUOUS'], D.shape, D.strides),
                'xs': (xs.dtype, xs.flags['C_CONTIGUOUS'], xs.shape, xs.strides),
                'весаC': [w.flags['C_CONTIGUOUS'] for w in веса],
                'ii_minmax': (int(ii.min()), int(ii.max())),
                'jj_minmax': (int(jj.min()), int(jj.max())),
            })
        return родная(xs, ys, веса, X, Y, D, ii, jj)
    return сплошь


def main():
    native.поставить()
    родная = укладка._сплошь
    укладка._сплошь = обёртка(родная)
    sys.argv = ['paint_copy2.py', '--src', r'E:\Neural\photocraft\work\733\733_matte_final.png',
                '--out', os.path.join(os.path.dirname(os.path.abspath(__file__)), '_dump_sp3'),
                '--side', '300', '--seed', '5', '--stages', '1234', '--fast']
    pc.main()
    укладка._сплошь = родная
    for i, з in enumerate(Записи):
        print('#%d ii=%s jj=%s X=%s D=%s xs=%s весаC=%s ii mm=%s jj mm=%s'
              % (i, з['ii'], з['jj'], з['X'], з['D'], з['xs'], з['весаC'],
                 з['ii_minmax'], з['jj_minmax']))


if __name__ == '__main__':
    main()
