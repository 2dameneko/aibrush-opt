# -*- coding: utf-8 -*-
"""Сколько снятых вызовов `_валик_бока` ядро применил С ИЗМЕНЕНИЕМ D (а не только no-op)."""
import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)
sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б.tail_valik_f64.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
                             ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                             ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
                             ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                             ctypes.c_double, ctypes.c_double, ctypes.c_double,
                             ctypes.c_uint8, ctypes.c_uint8, ctypes.c_double,
                             ctypes.c_void_p, ctypes.c_void_p]
б.tail_valik_f64.restype = ctypes.c_int
from кисть import укладка                          # noqa: E402
родная = укладка._валик_бока

class С:
    def __init__(self, nm, nr):
        self.nm, self.nr = nm, nr

class К:
    def __init__(self, плоская, остриё):
        self.форма = 'плоская' if плоская else 'круглая'
        self.остриё = остриё

def у(a):
    return ctypes.c_void_p(a.ctypes.data)

данные = np.load(os.path.join(ЗДЕСЬ, 'out', 'stroke_tail_dump.npz'))
вал = np.ascontiguousarray(np.array(list(укладка.Ч._ВАЛИК) + list(укладка.Ч._ОСТРАЯ[:2]), np.float64))
тот_же = изменено = отказ = плохо = 0
max_нк_прим = 0
i = 0
while 'в.D_%d' % i in данные:
    до = np.ascontiguousarray(данные['в.D_%d' % i], np.float64)
    эт = np.ascontiguousarray(данные['в.out_%d' % i], np.float64)
    m = данные['в.meta_%d' % i]
    n, nm = int(m[10]), int(m[0])
    nc, nr = int(m[11]), int(m[1])
    D2 = до.copy()
    код = б.tail_valik_f64(у(D2), n, nm,
                           у(np.ascontiguousarray(данные['в.p_%d' % i])),
                           у(np.ascontiguousarray(данные['в.расп_%d' % i])),
                           у(np.ascontiguousarray(данные['в.Вых_%d' % i])),
                           у(np.ascontiguousarray(данные['в.неровн_%d' % i])),
                           у(np.ascontiguousarray(данные['в.Hг_%d' % i])), nc, nr,
                           у(np.ascontiguousarray(данные['в.i0_%d' % i], np.int64)),
                           у(np.ascontiguousarray(данные['в.i1_%d' % i], np.int64)),
                           у(np.ascontiguousarray(данные['в.f0_%d' % i])),
                           у(np.ascontiguousarray(данные['в.f1_%d' % i])),
                           float(m[5]), float(m[6]), float(m[7]),
                           1 if m[8] else 0, 1 if m[2] else 0, float(m[3]), у(вал), у(вал[11:]))
    if код:
        отказ += 1
    else:
        if np.array_equal(D2.view(np.uint64), до.view(np.uint64)):
            тот_же += 1
        else:
            изменено += 1
            max_нк_прим = max(max_нк_прим, int(m[9]))
            if not np.array_equal(D2.view(np.uint64), эт.view(np.uint64)):
                плохо += 1
    i += 1
print('применило: no-op %d · с изменением D %d (из них не совпало %d) · отказ %d · макс nk у изменённых %d'
      % (тот_же, изменено, плохо, отказ, max_нк_прим))
