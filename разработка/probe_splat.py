# -*- coding: utf-8 -*-
"""Что реально приходит в `_брызги_разом`: типы, размеры, число полей, частоты."""
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))

from кисть import укладка                                   # noqa: E402
import paint_copy2 as pc                                    # noqa: E402

родной = укладка._брызги_разом
запис = []


def обёртка(xs, ys, bw, bh, веса, сдвиги):
    if len(запис) < 400:
        запис.append((xs.dtype.name, ys.dtype.name, [w.dtype.name for w in веса], len(xs),
                      bw, bh, len(веса), len(сдвиги)))
    return родной(xs, ys, bw, bh, веса, сдвиги)


укладка._брызги_разом = обёртка
sys.argv = ['x', '--src', r'E:\Neural\photocraft\work\733\733_matte_final.png',
            '--out', os.path.join(ЗДЕСЬ, 'out', '_probe'), '--side', '400', '--seed', '5',
            '--stages', '124', '--fast']
pc.main()
укладка._брызги_разом = родной

print('\nвызовов `_брызги_разом` записано:', len(запис))
if запис:
    print('типы xs/ys:', sorted({(з[0], з[1]) for з in запис}))
    print('типы веса  :', sorted({tuple(з[2]) for з in запис}))
    n = np.array([з[3] for з in запис])
    k = np.array([з[6] for з in запис])
    bw = np.array([з[4] for з in запис])
    bh = np.array([з[5] for з in запис])
    print('отсчётов n : min %d · медиана %d · max %d' % (n.min(), int(np.median(n)), n.max()))
    print('полей K    : %s' % sorted(set(k.tolist())))
    print('bw x bh    : %d..%d x %d..%d · макс. M = %.2f млн' % (
        bw.min(), bw.max(), bh.min(), bh.max(), (2 * bw * 2 * bh).max() / 1e6))
    print('макс. M*K  = %.2f млн чисел (%.1f МБ f64)' % (
        (2 * bw * 2 * bh * k).max() / 1e6, (2 * bw * 2 * bh * k).max() * 8 / 1e6))
