# -*- coding: utf-8 -*-
"""Один пиксель цвета расходится (#18). Ищем: цепочка тона на этом пикселе.

Печатаем V, V2, цвет до, цвет наш, цвет эталон, и что даёт numpy-тон по эталонному V2.
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
СУММА_ФЛ = ctypes.CFUNCTYPE(ctypes.c_double, ctypes.c_void_p, ctypes.c_size_t)
СУММА_ГЛ = СУММА_ФЛ(lambda а, n: float(np.sum(np.ctypeslib.as_array((ctypes.c_double * n).from_address(а)))))
б.rovnyat_f64.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
    ctypes.c_double, ctypes.c_double, ctypes.c_double,
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
    ctypes.c_double, ctypes.c_size_t, ctypes.c_double, ctypes.c_double, ctypes.c_double,
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
б.rovnyat_f64.restype = ctypes.c_int

sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))
from кисть import краска, числа, укладка                        # noqa: E402

БАЗ_Т = np.ascontiguousarray(краска.БАЗИС.T)
ОБР_Т = np.ascontiguousarray(краска.ОБРАТНО.T)
данные = np.load(os.path.join(ЗДЕСЬ, 'out', 'rovnyat_full.npz'))

i = 18
V = данные['V_%d' % i]
ц_исх = данные['ц_%d' % i]
W = float(данные['W%d' % i])
доля = float(данные['доля_%d' % i])
тау = float(данные['тау_%d' % i])
рядом = данные['рядом_%d' % i] if 'рядом_%d' % i in данные else None
цр = данные['ц_рядом_%d' % i] if 'ц_рядом_%d' % i in данные else None
тр = данные['трогает_%d' % i] if 'трогает_%d' % i in данные else None
сл = данные['след_%d' % i] if 'след_%d' % i in данные else None
эт_V2 = данные['V2_%d' % i]
эт_ц = данные['ц_после_%d' % i]

h, w = V.shape
v2 = np.zeros((h, w))
цвет = np.array(ц_исх, float, copy=True)
ушло = np.zeros((h, w))
б.rovnyat_f64(V.ctypes.data, v2.ctypes.data, цвет.ctypes.data, h, w, W, доля, тау,
              None if рядом is None else рядом.ctypes.data,
              None if цр is None else цр.ctypes.data,
              None if тр is None else тр.ctypes.data,
              None if сл is None else сл.ctypes.data,
              ушло.ctypes.data,
              числа._РОВНО, числа._РОВНО_ЩЕЛЬ, числа._МЕНИСК[0], числа._МЕНИСК[1],
              числа._МЕНИСК[2], числа._РОВНО_ТОН, краска.ПОЛОС, краска._ПОЛ,
              краска._ПОТОЛОК, краска._РАССЕЯНИЕ0, БАЗ_Т.ctypes.data, ОБР_Т.ctypes.data, СУММА_ГЛ)

d = цвет.view(np.uint64) != эт_ц.view(np.uint64)
пл = np.nonzero(d)
print('расхождений', int(d.sum()), 'из', эт_ц.size)
for k in range(min(5, пл[0].size)):
    y, x, c = пл[0][k], пл[1][k], пл[2][k]
    print('  (%d,%d,%d): наш %.20f · эталон %.20f' % (y, x, c, цвет[y, x, c], эт_ц[y, x, c]))
    print('     V=%.20f · V2=%.20f · ц0=%.20f' % (V[y, x], эт_V2[y, x], ц_исх[y, x, c]))

# Восстановим `есть` как движок
r = max(2, int(round(числа._РОВНО * W)))
nn = max(2, int(round(числа._РОВНО_ЩЕЛЬ * W)))
своя = V > 0.69 * тау
есть = укладка._мениск(своя, 0.5 * nn)
дыры = укладка._дыры(есть, max(числа._РОВНО * W, числа._МЕНИСК[1]))
if дыры is not None:
    есть |= дыры
чужая = (рядом > 0.69 * тау) & (сл > 0.5)
щ = укладка._шов(своя, чужая, тр > числа._МЕНИСК[2], сл > числа._МЕНИСК[2], W)
если_щ = щ is not None
if если_щ:
    есть |= щ
rц = max(r, int(round(числа._РОВНО_ТОН * W)))
рм = укладка._рамка(есть > 0.0, rц)
где, вес_ц, цв = есть[рм] > 0.0, (V * есть)[рм], цвет[рм]
кс = np.zeros((2 * краска.ПОЛОС,) + где.shape)
кс[:, где] = (краска.в_кс(цв[где]) * вес_ц[где][:, None]).T
ц_н = краска.из_кс(укладка._коробка_цвет(укладка._коробка_цвет(кс, rц), rц)[:, где].T /
                   np.maximum(укладка._коробка(укладка._коробка(вес_ц, rц), rц)[где], 1e-9)[:, None])
осталось = (V[рм][где] * (1.0 - доля))[:, None]
пришло = np.maximum(эт_V2[рм][где][:, None] - осталось, 0.0)
ц_нп = (цв[где] * осталось + ц_н * пришло) / np.maximum(осталось + пришло, 1e-12)
цв[где] = ц_нп

# а теперь numpy-цвет в этом пикселе
y, x, c = пл[0][0], пл[1][0], пл[2][0]
база = (y, x)
print('в кадре пиксель ((%d,%d)): рм=%s' % (база, рм))
print('наш %.20f · numpy %.20f · эталон %.20f' % (цвет[y, x, c], цв[y, x, c], эт_ц[y, x, c]))
