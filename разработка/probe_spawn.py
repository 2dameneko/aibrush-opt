# -*- coding: utf-8 -*-
"""Этап 10: spawn-процессы на Windows — дают то же число, что один проход, и не падают.

Задача самодостаточна: подложку строит внутри потомка (`_подложка_кусок`), потому что при spawn
память родителя не видна.

    python probe_spawn.py
"""

import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'движок'))

import numpy as np

from кисть import предел as Пр


def _поле_кусок_сам(з):
    """Самодостаточная задача поля: подложки нет в памяти потомка — строим её здесь."""
    кисть, W, px, краска, под, сырая, нагрузка, нажим, проходов, сид = з
    ключ = Пр._ключ_подложки(W, px, под, сырая, сид)
    if ключ not in Пр._ПОДЛОЖКИ:
        к, б = Пр._подложка_кусок((W, px, под, сырая, сид))
        Пр._запомнить(к, б)
    return Пр._поле_кусок(з)


def ок(х, у):
    return (np.array_equal(np.float64(х['L']).view(np.uint64), np.float64(у['L']).view(np.uint64))
            and np.array_equal(np.float64(х['σ_поля']).view(np.uint64),
                               np.float64(у['σ_поля']).view(np.uint64)))


def кисть():
    from кисть.кисть import Кисть
    from кисть import калибровка as кал
    return Кисть.из_файла(os.path.join(кал._ПРЕСЕТЫ, 'плоская_узкая.json'), ширина=2.0 * кал.ПХ_НА_ММ)


def прогон_spawn(кисть_о, задач, процессов):
    import multiprocessing as mp
    t = time.time()
    with mp.get_context('spawn').Pool(max(процессов, 1)) as пул:
        числа = пул.map(_поле_кусок_сам, задач, chunksize=1)
    return числа, time.time() - t


if __name__ == '__main__':
    к = кисть()
    арг = (к, 200.0, 8.0, (200, 120, 60), (200, 200, 200), False, 0.7, 0.6, 1)
    сиды = (1, 2, 3, 4)
    задач = [арг + (с,) for с in сиды]
    Пр._ЗАМЕРЫ.clear()
    Пр._ПОДЛОЖКИ.clear()
    посл = [_поле_кусок_сам(з) for з in задач]
    Пр._ЗАМЕРЫ.clear()
    Пр._ПОДЛОЖКИ.clear()
    пар, сек = прогон_spawn(к, задач, 4)
    плох = 0
    for з, а, б in zip(сиды, посл, пар):
        if not (np.array_equal(np.float64(а['L']).view(np.uint64), np.float64(б['L']).view(np.uint64))
                and np.array_equal(np.float64(а['Lс']).view(np.uint64),
                                   np.float64(б['Lс']).view(np.uint64))):
            плох += 1
            print('!! сид %d: L %.17g/%.17g · Lс %.17g/%.17g' %
                  (з, а['L'], б['L'], а['Lс'], б['Lс']))
    print('сидов %d · расхождений %d · spawn %.1f с' % (len(сиды), плох, сек))
