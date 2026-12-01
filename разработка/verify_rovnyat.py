# -*- coding: utf-8 -*-
"""Побитовая сверка `rovnyat_f64` с движком на НАСТОЯЩИХ вызовах (`dump_rovnyat.py --full N`).

    python dump_rovnyat.py --side 300 --full 60
    python verify_rovnyat.py
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
DLL = os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll')
б = ctypes.CDLL(DLL)

sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))
from кисть import краска                                       # noqa: E402
from кисть import числа                                        # noqa: E402


def _ар(а, n):
    return np.ctypeslib.as_array((ctypes.c_double * n).from_address(а))


def _сумма(а, n):
    return float(np.sum(_ар(а, n))) if n else 0.0


def _в_кс(а, n, полос, out):
    rgb = _ар(а, n * 3).reshape(n, 3)
    кс = краска.в_кс(rgb)
    _ар(out, n * 2 * полос).reshape(n, 2 * полос)[:] = кс


def _из_кс(а, n, полос, out):
    кс = _ар(а, n * 2 * полос).reshape(n, 2 * полос)
    rgb = краска.из_кс(кс)
    _ар(out, n * 3).reshape(n, 3)[:] = rgb


СУММА_ФЛ = ctypes.CFUNCTYPE(ctypes.c_double, ctypes.c_void_p, ctypes.c_size_t)
ЦВЕТ_ФЛ = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_void_p)
СУММА_ГЛ = СУММА_ФЛ(_сумма)
ВКС_ГЛ = ЦВЕТ_ФЛ(_в_кс)
ИКС_ГЛ = ЦВЕТ_ФЛ(_из_кс)

б.rovnyat_f64.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_size_t, ctypes.c_size_t,
    ctypes.c_double, ctypes.c_double, ctypes.c_double,
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
    ctypes.c_double, ctypes.c_double,
    ctypes.c_size_t,
    ctypes.c_double, ctypes.c_double, ctypes.c_double,
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
]
б.rovnyat_f64.restype = ctypes.c_int

данные = np.load(os.path.join(ЗДЕСЬ, 'out', 'rovnyat_full.npz'))

вызовов = 0
плохо = 0
по_ветке = {}
i = 0
while 'V_%d' % i in данные:
    V = данные['V_%d' % i]
    ц = данные['ц_%d' % i]
    W = float(данные['W%d' % i])
    доля = float(данные['доля_%d' % i])
    тау = float(данные['тау_%d' % i])
    рядом = данные['рядом_%d' % i] if 'рядом_%d' % i in данные else None
    цр = данные['ц_рядом_%d' % i] if 'ц_рядом_%d' % i in данные else None
    тр = данные['трогает_%d' % i] if 'трогает_%d' % i in данные else None
    сл = данные['след_%d' % i] if 'след_%d' % i in данные else None
    эталон_V2 = данные['V2_%d' % i]
    эталон_ц = данные['ц_после_%d' % i]
    эталон_ушло = данные['ушло_%d' % i] if 'ушло_%d' % i in данные else None

    h, w = V.shape
    v2 = np.zeros((h, w), np.float64)
    цвет = np.array(ц, np.float64, copy=True)
    ушло = np.zeros((h, w), np.float64)
    код = б.rovnyat_f64(
        V.ctypes.data, v2.ctypes.data, цвет.ctypes.data, h, w, W, доля, тау,
        None if рядом is None else рядом.ctypes.data,
        None if цр is None else цр.ctypes.data,
        None if тр is None else тр.ctypes.data,
        None if сл is None else сл.ctypes.data,
        ушло.ctypes.data,
        числа._РОВНО, числа._РОВНО_ЩЕЛЬ, числа._МЕНИСК[0], числа._МЕНИСК[1],
        числа._МЕНИСК[2], числа._РОВНО_ТОН, краска.ПОЛОС, краска._ПОЛ,
        краска._ПОТОЛОК, краска._РАССЕЯНИЕ0, СУММА_ГЛ, ВКС_ГЛ, ИКС_ГЛ)

    ветка = ('рядом' if рядом is not None else 'одна')
    по_ветке.setdefault(ветка, [0, 0])
    по_ветке[ветка][0] += 1
    вызовов += 1
    ок_v = np.array_equal(v2.view(np.uint64), эталон_V2.view(np.uint64))
    ок_ц = np.array_equal(цвет.view(np.uint64), эталон_ц.view(np.uint64))
    ок_у = (эталон_ушло is None and код == 0) or (
        эталон_ушло is not None and код == 1
        and np.array_equal(ушло.view(np.uint64), эталон_ушло.view(np.uint64)))
    if not (ок_v and ок_ц and ок_у):
        плохо += 1
        по_ветке[ветка][1] += 1
        if плохо <= 4:
            dV = int((v2.view(np.uint64) != эталон_V2.view(np.uint64)).sum())
            dC = int((цвет.view(np.uint64) != эталон_ц.view(np.uint64)).sum())
            print('!! #%d %s W=%.1f V2 %d/%d · цвет %d/%d · ушло %s (код %d)'
                  % (i, ветка, W, dV, эталон_V2.size, dC, эталон_ц.size,
                     '—' if эталон_ушло is None else 'есть', код))
    i += 1

print('\nровнять — сверка с оригиналом:')
print('   вызовов %d · несовпало %d %s' % (вызовов, плохо, '✓' if плохо == 0 else '✗'))
for ветка, (всего, бед) in sorted(по_ветке.items()):
    print('   %-10s %3d · несовпало %d' % (ветка, всего, бед))
sys.exit(1 if плохо else 0)
