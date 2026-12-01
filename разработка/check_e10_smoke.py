# -*- coding: utf-8 -*-
"""Е-10 дым: `х.варианты` с куском-замыканием заводится на Windows и считает (мелкий холст, 3 варианта)."""
import copy
import os
import sys

здесь = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(здесь), 'движок'))
sys.path.insert(0, os.path.join(здесь, 'windll_patch'))

import numpy as np

import кисть as К
from кисть import Холст, Кисть, путь_с_нажимом

ПРЕСЕТЫ = os.path.join(os.path.dirname(os.path.abspath(К.__file__)), '..', 'пресеты')

х = Холст(300, 240, грунт=(210, 200, 190), px_на_мм=4.0, ядра=1, подсказки=False)
к = Кисть.из_файла(os.path.join(ПРЕСЕТЫ, 'круглая.json'), ширина=40.0)
к0 = copy.deepcopy(к)


def кусок(у, i):
    т = путь_с_нажимом([(40 + 70 * i, 120), (120 + 70 * i, 120)], к.ширина, нажим=0.5, сид=7 + i)
    у.мазок(т, (200, 60, 60), к, сид=7 + i, слой='верх')
    у.досчитать()
    return {'i': i, 'L': round(float(у.средний()['L']), 4)}


вв = х.варианты(кусок, 3, (0, 0, 300, 240), ядра=3)
ок = True
for в in вв:
    к.__dict__.clear(); к.__dict__.update(copy.deepcopy(к0).__dict__)
    у = х.участок((0, 0, 300, 240))
    ответ = кусок(у, в.номер)
    same = np.array_equal(в.картинка, у.картинка()) and в.ответ == ответ
    ok = same
    print('вариант %d: ответ %r · картинка совпала с прямой: %s' % (в.номер, в.ответ, same))
sys.exit(0 if ok else 1)
