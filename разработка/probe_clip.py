# -*- coding: utf-8 -*-
"""`быстро.зажать`: сколько вызовов на скалярах и как numpy зажимает крайние случаи.

Если большая часть вызовов — на numpy-скалярах, у `зажать` есть быстрый путь на чистом Python:
ufunc-вызов на скаляре стоит тех же ~0,5–1 мкс, что и весь resto операции мазка вокруг него.
"""
import os
import sys
import time

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))

# --- семантика numpy clip на крайних значениях: что обязан воспроизвести Rust/Python
проба = np.array([np.nan, -0.0, 0.0, np.inf, -np.inf, 0.5, 1.0, 0.0, -1e-300, 1.0000000000000002])
эталон = np.clip(проба, 0.0, 1.0)
эталон_скаляр = [np.clip(float(в), 0.0, 1.0) for в in проба]


def быстрая(a, lo, hi):
    # строгие сравнения — как у npy_clip: `−0.0 < 0.0` ложно, поэтому знак нуля сохраняется
    # (с `<=` numpy дал −0.0, а мы бы вернули +0.0); NaN не проходит ни одно сравнение → NaN
    if a < lo:
        return lo
    if a > hi:
        return hi
    return a


print('значение            numpy.clip        a<lo/a>hi         совпало побитово')
for в, о, ос in zip(проба, эталон, эталон_скаляр):
    б = быстрая(float(в), 0.0, 1.0)
    то_же = np.float64(б).tobytes() == np.float64(о).tobytes()
    print('%-18r %-18r %-18r %s' % (в, о, б, 'да' if то_же else 'НЕТ'))
print('скалярные вызовы:', [repr(в) for в in эталон_скаляр])
print('массивные вызовы:', repr(эталон))

# --- сколько вызовов `зажать` приходится на скаляры
from кисть import быстро                                   # noqa: E402
import paint_copy2 as pc                                   # noqa: E402

родной = быстро.зажать
счёт = {'скаляр': 0, 'массив': 0, 'мелкий': 0, 'крупный': 0}
времена = {'скаляр': 0.0, 'массив': 0.0}


def обёртка(a, lo, hi):
    t = time.perf_counter()
    r = родной(a, lo, hi)
    d = time.perf_counter() - t
    if isinstance(a, np.ndarray) and a.ndim > 0:
        счёт['массив'] += 1
        времена['массив'] += d
        счёт['мелкий' if a.size <= 64 else 'крупный'] += 1
    else:
        счёт['скаляр'] += 1
        времена['скаляр'] += d
    return r


быстро.зажать = обёртка
for мод in list(sys.modules.values()):
    if getattr(мод, 'зажать', None) is родной:
        мод.зажать = обёртка
sys.argv = ['x', '--src', r'E:\Neural\photocraft\work\733\733_matte_final.png',
            '--out', os.path.join(ЗДЕСЬ, 'out', '_probe_clip'), '--side', '400', '--seed', '5',
            '--stages', '124', '--fast']
t0 = time.time()
pc.main()
print('\nпрогон %.0f с' % (time.time() - t0))
всего = счёт['скаляр'] + счёт['массив']
print('зажать: всего %d · скаляры %d (%.1f %%) · массивы %d (мелких %d, крупных %d)' % (
    всего, счёт['скаляр'], 100.0 * счёт['скаляр'] / max(всего, 1), счёт['массив'],
    счёт['мелкий'], счёт['крупный']))
print('время в них: скаляры %.2f с · массивы %.2f с' % (времена['скаляр'], времена['массив']))

# --- сколько даёт быстрый путь на скаляре
x = np.float64(0.42)
t = time.perf_counter()
for _ in range(200000):
    родной(x, 0.0, 1.0)
т_нп = time.perf_counter() - t
t = time.perf_counter()
for _ in range(200000):
    быстрая(x, 0.0, 1.0)
т_пир = time.perf_counter() - t
print('\n200000 вызовов на numpy-скаляре: ufunc %.3f с · быстрый путь %.3f с (×%.2f)'
      % (т_нп, т_пир, т_нп / max(т_пир, 1e-9)))
