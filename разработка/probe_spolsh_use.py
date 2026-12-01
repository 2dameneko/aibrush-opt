# -*- coding: utf-8 -*-
"""Сколько раз ядро `_сплошь` реально считается, а сколько — фолбэк (и почему)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'движок'))

import numpy as np
import native

import paint_copy2 as pc
from кисть import укладка

Стат = {'ядро': 0, 'фолбэк': 0, 'причин': {}}


def обёртка(родная):
    def сплошь(xs, ys, веса, X, Y, D, ii, jj):
        причина = None
        if ii.size == 0:
            причина = 'ii 0'
        elif not X.flags['C_CONTIGUOUS']:
            причина = 'X не C'
        elif not Y.flags['C_CONTIGUOUS']:
            причина = 'Y не C'
        elif not D.flags['C_CONTIGUOUS']:
            причина = 'D не C'
        elif not ii.flags['C_CONTIGUOUS']:
            причина = 'ii не C'
        elif not jj.flags['C_CONTIGUOUS']:
            причина = 'jj не C'
        elif ii.min() < 0 or ii.max() >= X.shape[0]:
            причина = 'ii вне'
        elif jj.min() < 0 or jj.max() >= X.shape[1]:
            причина = 'jj вне'
        if причина is None:
            Стат['ядро'] += 1
        else:
            Стат['фолбэк'] += 1
            Стат['причин'][причина] = Стат['причин'].get(причина, 0) + 1
        return родная(xs, ys, веса, X, Y, D, ii, jj)
    return сплошь


def main():
    native.поставить()
    родная = укладка._сплошь
    укладка._сплошь = обёртка(родная)
    sys.argv = ['paint_copy2.py', '--src', r'E:\Neural\photocraft\work\733\733_matte_final.png',
                '--out', os.path.join(os.path.dirname(os.path.abspath(__file__)), '_dump_sp2'),
                '--side', '300', '--seed', '5', '--stages', '1234', '--fast']
    pc.main()
    укладка._сплошь = родная
    укладка._сплошь = родная
    print('ядро: %d · фолбэк: %d · причины: %s' % (Стат['ядро'], Стат['фолбэк'], Стат['причин']))


if __name__ == '__main__':
    main()
