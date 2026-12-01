# -*- coding: utf-8 -*-
"""Побитовая сверка `vmeshat_f64` с движком на НАСТОЯЩИХ вызовах (`dump_vmeshat.py`).

    python verify_vmeshat.py
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))

sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))
from кисть import краска                                       # noqa: E402

ЦВЕТ_ФЛ = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_void_p)


def _ар(а, n):
    return np.ctypeslib.as_array((ctypes.c_double * n).from_address(а))


def _в_кс(а, n, полос, out):
    rgb = _ар(а, n * 3).reshape(n, 3)
    кс = краска.в_кс(rgb)
    _ар(out, n * 2 * полос).reshape(n, 2 * полос)[:] = кс


def _из_кс(а, n, полос, out):
    кс = _ар(а, n * 2 * полос).reshape(n, 2 * полос)
    rgb = краска.из_кс(кс)
    _ар(out, n * 3).reshape(n, 3)[:] = rgb


ВКС_ГЛ = ЦВЕТ_ФЛ(_в_кс)
ИКС_ГЛ = ЦВЕТ_ФЛ(_из_кс)

б.vmeshat_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                          ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
                          ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                          ctypes.c_void_p, ctypes.c_void_p]
б.vmeshat_f64.restype = ctypes.c_int

данные = np.load(os.path.join(ЗДЕСЬ, 'out', 'vmeshat_dump.npz'))
вызовов = 0
плохо = 0
i = 0
while 'V_%d' % i in данные:
    V = np.ascontiguousarray(данные['V_%d' % i], np.float64)
    вм = np.ascontiguousarray(данные['вм_%d' % i], np.float64) if 'вм_%d' % i in данные else None
    цн = np.ascontiguousarray(данные['цн_%d' % i], np.float64)
    cо = np.ascontiguousarray(данные['cо_%d' % i], np.float64)
    eps = float(данные['eps_%d' % i])
    эталон_m = данные['m_%d' % i]
    эталон_ц = данные['цв_%d' % i]
    h, w = V.shape
    m = np.empty((h, w), np.float64)
    цв = np.empty((h, w, 3), np.float64)
    код = б.vmeshat_f64(V.ctypes.data, None if вм is None else вм.ctypes.data,
                        цн.ctypes.data, cо.ctypes.data, h, w, eps,
                        m.ctypes.data, цв.ctypes.data, краска.ПОЛОС, ВКС_ГЛ, ИКС_ГЛ)
    вызовов += 1
    ок = (np.array_equal(m.view(np.uint64), эталон_m.view(np.uint64))
          and np.array_equal(цв.view(np.uint64), эталон_ц.view(np.uint64)))
    if not ок:
        плохо += 1
        if плохо <= 4:
            dm = int((m.view(np.uint64) != эталон_m.view(np.uint64)).sum())
            dц = int((цв.view(np.uint64) != эталон_ц.view(np.uint64)).sum())
            print('!! #%d %s: M %d/%d · цвет %d/%d (код %d)'
                  % (i, 'вмешано' if вм is not None else 'нет', dm, эталон_m.size, dц, эталон_ц.size, код))
    i += 1

print('\n_вмешать — сверка с оригиналом:')
print('   вызовов %d · несовпало %d %s' % (вызовов, плохо, '✓' if плохо == 0 else '✗'))
sys.exit(1 if плохо else 0)
