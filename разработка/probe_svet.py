# -*- coding: utf-8 -*-
"""Недетерминизм нитей: зависит ли от `свет=True` (холст сам запускает потоки) или от самого движка.

Проверяем `предел_светлоты` с свет=False и свет=True в нитях/посл — дважды.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'движок'))

import numpy as np

from кисть.кисть import Кисть
from кисть import калибровка as кал
from кисть import предел as Пр


def прогон(процессов, свет):
    Пр.ПРОЦЕССОВ = процессов
    Пр._ЗАМЕРЫ.clear()
    Пр._ПОДЛОЖКИ.clear()
    к = Кисть.из_файла(os.path.join(кал._ПРЕСЕТЫ, 'плоская_узкая.json'), ширина=2.0 * кал.ПХ_НА_ММ)
    return Пр.предел_светлоты(к, (200, 120, 60), 200, нагрузка=0.7, нажим=0.6, проходов=1,
                              px_на_мм=2.0, свет=свет)

def ок(х, у):
    return (np.array_equal(np.float64(х['L']).view(np.uint64), np.float64(у['L']).view(np.uint64))
            and np.array_equal(np.float64(х['σ_поля']).view(np.uint64),
                               np.float64(у['σ_поля']).view(np.uint64)))


if __name__ == '__main__':
    for свет in (False, True):
        а1, а2 = прогон(1, свет), прогон(1, свет)
        б1, б2 = прогон(8, свет), прогон(8, свет)
        print('свет=%-5s · посл стабилен: %s · нити стабильны: %s · нити==посл: %s' % (
            свет, ок(а1, а2), ок(б1, б2), ок(а1, б1)))
