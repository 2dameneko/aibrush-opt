# -*- coding: utf-8 -*-
"""Сколько раз ядро `_сплошь` реально считалось: обёртка стоит ДО native, вызывает native и
  смотрит, вернулось ли копией (код 1) — по признаку, что xs не тот же объект."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'движок'))

import numpy as np
import native

import paint_copy2 as pc
from кисть import укладка

Стат = {'ядро': 0, 'фолбэк': 0}


def обёртка(родная_native):
    def сплошь(xs, ys, веса, X, Y, D, ii, jj):
        x0, y0, w0 = родная_native(xs, ys, веса, X, Y, D, ii, jj)
        if isinstance(x0, np.ndarray) and x0.size != xs.size:
            Стат['ядро'] += 1
        else:
            Стат['фолбэк'] += 1
        return x0, y0, w0
    return сплошь


def main():
    native.поставить()
    родная_натив = укладка._сплошь           # это native.сплошь (обёртка)
    укладка._сплошь = обёртка(родная_натив)
    sys.argv = ['paint_copy2.py', '--src', r'E:\Neural\photocraft\work\733\733_matte_final.png',
                '--out', os.path.join(os.path.dirname(os.path.abspath(__file__)), '_dump_sp4'),
                '--side', '300', '--seed', '5', '--stages', '1234', '--fast']
    pc.main()
    print('ядро: %d · фолбэк: %d' % (Стат['ядро'], Стат['фолбэк']))


if __name__ == '__main__':
    main()
