# -*- coding: utf-8 -*-
"""Точки расхождения цвета в #18 и блока, к которым они относятся (тон или шов)."""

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
рядом = данные['рядом_%d' % i]
цр = данные['ц_рядом_%d' % i]
тр = данные['трогает_%d' % i]
сл = данные['след_%d' % i]
эт_V2 = данные['V2_%d' % i]
эт_ц = данные['ц_после_%d' % i]

h, w = V.shape
v2 = np.zeros((h, w))
цвет = np.array(ц_исх, float, copy=True)
ушло = np.zeros((h, w))
код = б.rovnyat_f64(V.ctypes.data, v2.ctypes.data, цвет.ctypes.data, h, w, W, доля, тау,
                    рядом.ctypes.data, цр.ctypes.data, тр.ctypes.data, сл.ctypes.data,
                    ушло.ctypes.data,
                    числа._РОВНО, числа._РОВНО_ЩЕЛЬ, числа._МЕНИСК[0], числа._МЕНИСК[1],
                    числа._МЕНИСК[2], числа._РОВНО_ТОН, краска.ПОЛОС, краска._ПОЛ,
                    краска._ПОТОЛОК, краска._РАССЕЯНИЕ0, БАЗ_Т.ctypes.data, ОБР_Т.ctypes.data,
                    СУММА_ГЛ)

# восстановим есть/щель
r = max(2, int(round(числа._РОВНО * W)))
nn = max(2, int(round(числа._РОВНО_ЩЕЛЬ * W)))
своя = V > 0.69 * тау
есть = укладка._мениск(своя, 0.5 * nn)
дыры = укладка._дыры(есть, max(числа._РОВНО * W, числа._МЕНИСК[1]))
if дыры is not None:
    есть |= дыры
чужая = (рядом > 0.69 * тау) & (сл > 0.5)
щ = укладка._шов(своя, чужая, тр > числа._МЕНИСК[2], сл > числа._МЕНИСК[2], W)
if щ is not None:
    есть |= щ
    nn = max(nn, int(np.ceil(max(числа._МЕНИСК[0] * W, числа._МЕНИСК[1]))))
где_всего = int((есть > 0).sum())
ш_всего = 0 if щ is None else int(щ.sum())
кадр_т = укладка._рамка(есть > 0, max(r, int(round(числа._РОВНО_ТОН * W))))
кадр_ш = укладка._рамка(щ, nn) if щ is not None else None
print('где_всего=%d ш_всего=%d nn=%d' % (где_всего, ш_всего, nn))

d = цвет.view(np.uint64) != эт_ц.view(np.uint64)
пл = np.nonzero(d)
print('расхождений', int(d.sum()), 'из', эт_ц.size)
for k in range(min(6, пл[0].size)):
    y, x, c = пл[0][k], пл[1][k], пл[2][k]
    в_шве = щ is not None and щ[y, x]
    в_есть = есть[y, x]
    print('  (%d,%d,%d): наш %.20f эталон %.20f | в шве %s · в есть %s'
          % (y, x, c, цвет[y, x, c], эт_ц[y, x, c], в_шве, в_есть))
