# -*- coding: utf-8 -*-
"""Е-10 до правки: как ломаются измерители на Windows.

1. `х.варианты` — `get_context('fork')` в варианты.py:280 → ValueError на Windows;
2. `предел._разом` — без `потоки=True` на Windows идёт последовательно (замер времени 8 задач
   подряд против одной: время линейно числу задач, параллели нет).
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'движок'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # windll_patch (sitecustomize)

import numpy as np

from кисть import Холст, Кисть, путь_с_нажимом
from кисть import калибровка as кал
from кисть import предел as Пр

ПРЕСЕТЫ = os.path.join(os.path.dirname(os.path.abspath(__import__('кисть').__file__)), '..', 'пресеты')


def reproduce_варианты():
    х = Холст(300, 240, грунт=(210, 200, 190), px_на_мм=4.0, ядра=1, подсказки=False, замер=False)
    к = Кисть.из_файла(os.path.join(ПРЕСЕТЫ, 'круглая.json'), ширина=40.0)

    def кусок(у, i):
        т = путь_с_нажимом([(60 + 40 * i, 120), (140 + 40 * i, 120)], 40.0, нажим=0.5, сид=7 + i)
        у.мазок(т, (200, 60, 60), к, сид=7 + i, слой='верх')
        return i

    try:
        вв = х.варианты(кусок, 3, (0, 0, 300, 240))
        print('варианты: РАБОТАЕТ,', len(вв), 'варианта')
    except BaseException as e:
        print('варианты: %s: %s' % (type(e).__name__, e))


def reproduce_предел():
    from кисть.предел import _ключ_подложки, _подложка_кусок, _поле_кусок, _разом
    к = Кисть.из_файла(os.path.join(кал._ПРЕСЕТЫ, 'плоская_узкая.json'), ширина=2.0 * кал.ПХ_НА_ММ)
    from кисть.краска import Краска
    W, px = 2.0 * кал.ПХ_НА_ММ, 2.0
    краска = Краска((200.0, 120.0, 60.0))
    под = (200.0, 200.0, 200.0)
    сиды = tuple(range(41001, 41001 + 8))
    # подложки прогреваем (в одном процессе им всё равно)
    for с in сиды:
        кл, б = _подложка_кусок((W, px, под, False, с))
        Пр._запомнить(кл, б)
    зз = [(к.с(), W, px, краска, под, False, 0.7, 0.6, 1, с) for с in сиды]

    Пр.ПРОЦЕССОВ = 8
    т0 = time.perf_counter()
    р8 = _разом(_поле_кусок, зз)
    с8 = time.perf_counter() - т0
    Пр.ПРОЦЕССОВ = 1
    т0 = time.perf_counter()
    р1 = [_поле_кусок(з) for з in зз]
    с1 = time.perf_counter() - т0
    совп = all(np.array_equal(а[q], б[q]) for а, б in zip(р8, р1) for q in а)
    import threading
    print('предел._разом: 8 задач за %5.2f с (ПРОЦЕССОВ=8), последовательно %5.2f с · ответы совпали: %s'
          % (с8, с1, совп))
    print('  нитей в момент после замера:', threading.active_count(),
          ' — если время 8 задач ≈ времени 8 последовательных, параллели нет')


if __name__ == '__main__':
    reproduce_варианты()
    reproduce_предел()
