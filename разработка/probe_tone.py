# -*- coding: utf-8 -*-
"""Проверка тонального блока `_ровнять` отдельно: по нашему V2 считаем тон numpy и сверяем с нашим цветом.

Если numpy-тон(V2) совпадает с эталоном движка, а наш цвет нет — ошибка в нашем тоне (в_кс/из_кс/порядок).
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
    ctypes.c_void_p, ctypes.c_void_p, ]
б.rovnyat_f64.restype = ctypes.c_int

sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))
from кисть import краска, числа, укладка                        # noqa: E402

БАЗ_Т = np.ascontiguousarray(краска.БАЗИС.T)
ОБР_Т = np.ascontiguousarray(краска.ОБРАТНО.T)
данные = np.load(os.path.join(ЗДЕСЬ, 'out', 'rovnyat_full.npz'))

i = int(sys.argv[1]) if len(sys.argv) > 1 else 0
V = данные['V_%d' % i]
ц = данные['ц_%d' % i]
W = float(данные['W%d' % i])
доля = float(данные['доля_%d' % i])
тау = float(данные['тау_%d' % i])
рядом = данные['рядом_%d' % i] if 'рядом_%d' % i in данные else None
цр = данные['ц_рядом_%d' % i] if 'ц_рядом_%d' % i in данные else None
тр = данные['трогает_%d' % i] if 'трогает_%d' % i in данные else None
сл = данные['след_%d' % i] if 'след_%d' % i in данные else None
эт_V2 = данные['V2_%d' % i]
эт_ц = данные['ц_%d' % i]
эт_ушло = данные['ушло_%d' % i] if 'ушло_%d' % i in данные else None

h, w = V.shape
v2 = np.zeros((h, w), np.float64)
цвет = np.array(ц, np.float64, copy=True)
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

# --- numpy-тон по нашему V2 (повторение блока)
есть = (V > 0.0)
# настоящая `есть` не совпадает с V>0 — берём из движка: пересчитаем всё, но тон сделаем сами
# поэтому просто воспроизводим оригинальный _ровнять целиком и берём его цвет как точку отсчёта
родная_V2, родная_ушло = укладка._ровнять(V.copy(), ц.copy(), W, доля, тау, рядом, цр, тр, сл, None)
# оригинал меняет цвет на месте — но копию мы передали
# ВНИМАНИЕ: ц.copy() -> цвет внутри изменён, эталон движка у нас в эт_ц
print('ветка:', 'рядом' if рядом is not None else 'одна')
print('наш код:', код, '· ушло эталон:', 'None' if эт_ушло is None else 'есть')
print('V2: наш == эталон', np.array_equal(v2.view(np.uint64), эт_V2.view(np.uint64)))
print('цвет: наш == эталон', np.array_equal(цвет.view(np.uint64), эт_ц.view(np.uint64)))

# где расхождение и какого размера
d = (цвет.view(np.uint64) != эт_ц.view(np.uint64))
if d.any():
    макс = np.max(np.abs(цвет - эт_ц))
    print('   расхождений %d из %d · макс %.3e' % (int(d.sum()), эт_ц.size, макс))
    # проверим: может, наш цвет = эталон при другой доле/порядке?
    print('   примеры (наш, эталон):')
    for (y, x, c) in zip(*np.nonzero(d)[:3]):
        pass
    первые = np.nonzero(d)[0][:5]
    for idx in первые:
        y, x, c = idx
        print('     %s: наш %.17f · эталон %.17f' % ((y, x, c), цвет[y, x, c], эт_ц[y, x, c]))
