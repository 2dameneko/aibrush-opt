# -*- coding: utf-8 -*-
"""Побитовая сверка `ton_borozdy_f64` с движком на НАСТОЯЩИХ вызовах (`dump_tonbor.py`).

    python verify_tonbor.py
"""

import ctypes
import os
import pickle
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б.ton_borozdy_f64.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
    ctypes.c_double, ctypes.c_double,
    ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_void_p,
    ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_void_p,
]
б.ton_borozdy_f64.restype = None

sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))
from кисть import числа                                       # noqa: E402

ТОН0 = tuple(float(v) for v in числа._БОР_ТОН[:4])
Т4 = np.ascontiguousarray(числа._БОР_ТОН[4], np.float64)
ВЕСА = tuple(float(v) for v in числа._БОР_ТОН_ВЕС)

with open(os.path.join(ЗДЕСЬ, 'out', 'tonbor_dump.pkl'), 'rb') as ф:
    Записи = pickle.load(ф)

вызовов = 0
плохо = 0
for i, ((скр, проф, мас, вид, ved, недомес, ds), эталон) in enumerate(Записи):
    n, nv = скр.shape
    nm = проф.shape[1]
    скр = np.ascontiguousarray(скр, np.float64)
    проф = np.ascontiguousarray(проф, np.float64)
    мас = np.ascontiguousarray(мас, np.float64)
    вид = np.ascontiguousarray(вид, np.float64)
    ved = np.ascontiguousarray(ved, np.int64)
    out = np.empty((n, nm, 3), np.float64)
    б.ton_borozdy_f64(скр.ctypes.data, проф.ctypes.data, мас.ctypes.data, вид.ctypes.data,
                      ved.ctypes.data, n, nv, nm, недомес, ds,
                      ТОН0[0], ТОН0[1], ТОН0[2], ТОН0[3], ctypes.c_void_p(Т4.ctypes.data),
                      ВЕСА[0], ВЕСА[1], ВЕСА[2], ctypes.c_void_p(out.ctypes.data))
    вызовов += 1
    ок = np.array_equal(out.view(np.uint64), эталон.view(np.uint64))
    if not ок:
        плохо += 1
        if плохо <= 4:
            d = int((out.view(np.uint64) != эталон.view(np.uint64)).sum())
            print('!! #%d n=%d nv=%d nm=%d · расхождений %d из %d' % (i, n, nv, nm, d, эталон.size))

print('\nтон_борозды — сверка с оригиналом:')
print('   вызовов %d · несовпало %d %s' % (вызовов, плохо, '✓' if плохо == 0 else '✗'))
sys.exit(1 if плохо else 0)
