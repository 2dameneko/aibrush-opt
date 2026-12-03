# -*- coding: utf-8 -*-
"""Почему чистка идёт 16 минут и что из альтернатив даёт тот же отсев быстрее.

Медленно: nd.median_filter(size=9) по всему кадру 3843x2880 — 4 раза (1 на детектор
+ 3 на цвет замены). Проверяем замены:
  * серый морфологический closing (закрывает тёмные точки — и есть «фон без крапин»);
  * медиана по кадру в 2 раза меньше с последующим аплифтом;
  * медиана цвета только в окрестностях целей (bbox), не по всему кадру.
Смотрим время И совпадение маски отсева с эталонной (медиана по полному кадру).
"""
import time

import numpy as np
from PIL import Image
from scipy import ndimage as nd

Image.MAX_IMAGE_PIXELS = None
ПУТЬ = r'D:\Neural\log\!Ready\04 Karyl\701-750\732\airbrush\4k\for_blend\слои\композит.png'
a = np.asarray(Image.open(ПУТЬ).convert('RGB'), dtype=np.uint8)
L = a.astype(np.float32).mean(2)
print('кадр', a.shape[:2], '%.1f Мпикселей' % (L.size / 1e6))


def время(имя, fn):
    т = time.perf_counter()
    р = fn()
    print('  %-34s %6.1f с' % (имя, time.perf_counter() - т))
    return р


база = время('медиана size=9, полный кадр (эталон)', lambda: nd.median_filter(L, size=9, mode='nearest'))
закрыт = время('серый closing size=9', lambda: nd.grey_closing(L, size=9))
н2 = время('медиана в 2 раза меньше кадра', lambda: nd.median_filter(L[::2, ::2], size=5, mode='nearest'))
h, w = база.shape
ап = время('аплифт той медианы до кадра', lambda: np.kron(н2, np.ones((2, 2), np.float32))[:h, :w])

эталон = (база - L) > 18
for имя, б in (('closing', закрыт), ('медиана/аплифт', ап)):
    м = (б - L) > 18
    пер = int((м & эталон).sum()); в = int((м | эталон).sum())
    print('  маска отсева vs эталон: %s — совпадение %.1f %% · пикселей %d против %d'
          % (имя, 100.0 * пер / max(1, в), int(м.sum()), int(эталон.sum())))

# цвет замены: полный кадр против только окрестностей целей
метки, n = nd.label(эталон)
площ = np.bincount(метки.ravel())
целим = np.zeros_like(эталон)
берём = (площ >= 1) & (площ <= 40)
берём[0] = False
целим = берём[метки]
print('целей: %d блобов · %d пикселей (%.2f %% кадра)' % (int(берём.sum()), int(целим.sum()), 100 * целим.mean()))
полный = время('медиана цвета, 3 канала по кадру', lambda: [nd.median_filter(a[..., к], size=9, mode='nearest') for к in range(3)])
р = nd.binary_dilation(целим, iterations=5)
метк, к_ = nd.label(р)
обл = nd.find_objects(метк)
площадь = sum(int((с[0].stop - с[0].start) * (с[1].stop - с[1].start)) for с in обл)
print('областей: %d · их прямоугольники занимают %.1f %% кадра' % (к_, 100.0 * площадь / L.size))


def по_областям():
    вых = []
    for к in range(3):
        слой = a[..., к]
        рез = слой.copy()
        for срез in обл:
            м = nd.median_filter(слой[срез], size=9, mode='nearest')
            рез[срез] = np.where(целим[срез], м, слой[срез])
        вых.append(рез)
    return вых


част = время('медиана цвета только в областях', по_областям)
этал_к = полный[0][целим]
нов_к = част[0][целим]
print('цвет замены совпадает побитово: %s · макс расхождение %d'
      % (bool((этал_к == нов_к).all()), int(np.abs(этал_к.astype(int) - нов_к.astype(int)).max())))
