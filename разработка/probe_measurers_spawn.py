# -*- coding: utf-8 -*-
"""Этап 10: пересчёт измерителей в spawn-процессах на Windows — считает и совпадает с одним проходом.

    python probe_measurers_spawn.py

Берём малое число задач (не всю таблицу) и сравниваем spawn (процессы) с последовательностью.
Сравнение рекурсивное: словари/списки/числа, числа — побитово.
"""

import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'движок'))

import multiprocessing as mp

import numpy as np


def срав(а, б, путь=''):
    """Рекурсивно: числа — побитово, списки/словари — по элементам."""
    плох = []
    if isinstance(а, dict) and isinstance(б, dict):
        for к in а:
            if к in б:
                плох += срав(а[к], б[к], путь + '.' + str(к))
    elif isinstance(а, (list, tuple)) and isinstance(б, (list, tuple)):
        if len(а) != len(б):
            плох.append((путь, 'len', len(а), len(б)))
        else:
            for x, y in zip(а, б):
                плох += срав(x, y, путь)
    else:
        try:
            x, y = float(а), float(б)
            if not np.array_equal(np.float64(x).view(np.uint64), np.float64(y).view(np.uint64)):
                плох.append((путь, x, y))
        except (TypeError, ValueError):
            if а != б:
                плох.append((путь, а, б))
    return плох


def сверка(имя, ф, задач, процессов):
    посл = [ф(з) for з in задач]
    t = time.time()
    with mp.get_context('spawn').Pool(процессов) as пул:
        пар = пул.map(ф, задач, chunksize=1)
    сек = time.time() - t
    плох = 0
    for з, а, б in zip(задач, посл, пар):
        п = срав(а, б, str(з)[:40])
        if п:
            плох += len(п)
            for путь, x, y in п[:3]:
                print('!! %s: %r/%.17g vs %.17g' % (путь, x, x, y))
    print('%-22s задач %d · расхождений %d · spawn %.1f с' % (имя, len(задач), плох, сек))


if __name__ == '__main__':
    from кисть import ряды
    узлы = [('плоская_узкая', 2.0, н, нж, 'кроющая', 0)
            for (н, нж) in ((0.7, 0.6), (0.5, 0.4), (0.9, 0.8))]
    сверка('ряды.замер', ряды._узел, узлы, 3)

    from кисть import калибровка as кал
    кз = [('плоская_узкая', 2.0, 0.7, 0.6, 'кроющая', 0),
          ('плоская_узкая', 2.0, 0.5, 0.4, 'кроющая', 0)]
    сверка('калибр.замер', кал._узел, кз, 2)
