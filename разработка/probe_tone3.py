# -*- coding: utf-8 -*-
"""Сверка тона: numpy-код оригинала против нашего Rust-цвета и против эталона (цвет после).

    python probe_tone3.py 1
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б.rovnyat_f64.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
    ctypes.c_double, ctypes.c_double, ctypes.c_double,
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
    ctypes.c_double, ctypes.c_size_t, ctypes.c_double, ctypes.c_double, ctypes.c_double,
    ctypes.c_void_p, ctypes.c_void_p]
б.rovnyat_f64.restype = ctypes.c_int

sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))
from кисть import краска, числа, укладка                        # noqa: E402

БАЗ_Т = np.ascontiguousarray(краска.БАЗИС.T)
ОБР_Т = np.ascontiguousarray(краска.ОБРАТНО.T)
данные = np.load(os.path.join(ЗДЕСЬ, 'out', 'rovnyat_full.npz'))

i = int(sys.argv[1]) if len(sys.argv) > 1 else 1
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
эт_ушло = данные['ушло_%d' % i] if 'ушло_%d' % i in данные else None

h, w = V.shape
v2 = np.zeros((h, w), np.float64)
цвет = np.array(ц_исх, np.float64, copy=True)
ушло = np.zeros((h, w), np.float64)
код = б.rovnyat_f64(V.ctypes.data, v2.ctypes.data, цвет.ctypes.data, h, w, W, доля, тау,
                    None if рядом is None else рядом.ctypes.data,
                    None if цр is None else цр.ctypes.data,
                    None if тр is None else тр.ctypes.data,
                    None if сл is None else сл.ctypes.data,
                    ушло.ctypes.data,
                    числа._РОВНО, числа._РОВНО_ЩЕЛЬ, числа._МЕНИСК[0], числа._МЕНИСК[1],
                    числа._МЕНИСК[2], числа._РОВНО_ТОН, краска.ПОЛОС, краска._ПОЛ,
                    краска._ПОТОЛОК, краска._РАССЕЯНИЕ0, БАЗ_Т.ctypes.data, ОБР_Т.ctypes.data)

print('ветка:', 'рядом' if рядом is not None else 'одна', '· код', код)
print('V2 наш == эталон', np.array_equal(v2.view(np.uint64), эт_V2.view(np.uint64)))
print('цвет наш == эталон', np.array_equal(цвет.view(np.uint64), эт_ц.view(np.uint64)))
d = цвет.view(np.uint64) != эт_ц.view(np.uint64)
if d.any():
    print('   цвет расхождений %d/%d · макс %.3e' % (int(d.sum()), эт_ц.size,
                                                   np.max(np.abs(цвет - эт_ц))))
    пл = np.nonzero(d)
    for k in range(min(3, пл[0].size)):
        y, x, c = пл[0][k], пл[1][k], пл[2][k]
        print('     (%d,%d,%d): наш %.17f · эталон %.17f · V=%.5f V2=%.5f'
              % (y, x, c, цвет[y, x, c], эт_ц[y, x, c], V[y, x], эт_V2[y, x]))

if эт_ушло is not None:
    dу = ушло.view(np.uint64) != эт_ушло.view(np.uint64)
    print('ушло наш == эталон', not dу.any(), '· расхождений', int(dу.sum()))
