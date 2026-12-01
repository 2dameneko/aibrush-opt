# -*- coding: utf-8 -*-
"""Почему предел в параллели ≠ один проход: сравниваем поле по каждому сиду.

    python probe_seeds.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'движок'))

import numpy as np

from кисть.предел import _поле_кусок, поле
from кисть import _процессы
from кисть.кисть import Кисть
from кисть import калибровка as кал
from кисть import предел as Пр

СИДЫ = Пр.СИДЫ

АРГ = ('плоская_узкая', 2.0, 0.7, 0.6, (200, 120, 60), 200, 1, 1)


def поле_сид(сид):
    return поле(АРГ[0], АРГ[1], АРГ[2], АРГ[3], АРГ[4], АРГ[5], сид, проходов=1)

if __name__ == '__main__':
    посл = [поле_сид(с) for с in СИДЫ]
    пар1 = _процессы.разом(поле_сид, СИДЫ, процессов=8, потоки=True)
    пар2 = _процессы.разом(поле_сид, СИДЫ, процессов=2, потоки=True)
    плох = []
    for сид, а, б, в in zip(СИДЫ, посл, пар1, пар2):
        ок1 = np.array_equal(np.float64(а[0]).view(np.uint64), np.float64(б[0]).view(np.uint64))
        ок2 = np.array_equal(np.float64(а[0]).view(np.uint64), np.float64(в[0]).view(np.uint64))
        if not (ок1 and ок2):
            плох.append((сид, а[0], б[0], в[0]))
    print('сидов:', len(СИДЫ), '· расхождений:', len(плох))
    for сид, а, б, в in плох[:8]:
        print('  сид %d: посл %.17g · 8 нитей %.17g · 2 нити %.17g' % (сид, а, б, в))
    средн_посл = np.mean([р[0] for р in посл])
    средн_8 = np.mean([р[0] for р in пар1])
    print('среднее посл %.17g · 8 нитей %.17g' % (средн_посл, средн_8))
