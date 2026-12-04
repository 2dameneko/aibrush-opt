# -*- coding: utf-8 -*-
"""Проверка стадии чистки: побитовость замены, что удаляется, что цело, сколько стоит.

Лист — контрольная карточка b085_p20 БЕЗ правила движка (2800 px, copy 2a4e4b53), то есть
боевой вид вечернего контроля.

    python -X utf8 проверка_чистка.py
"""
import os
import shutil
import sys
import tempfile
import time

import numpy as np
from PIL import Image
from scipy import ndimage as nd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import чистка_крапин as ч          # noqa: E402

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
ЛИСТ = os.path.join(ЗДЕСЬ, 'out', '_coord', 'card_b085_p20_доп_1', 'copy_flat.png')
if not os.path.exists(ЛИСТ):
    sys.exit('нет листа: %s (сними карточку с --кольцо 0)' % ЛИСТ)

a = np.asarray(Image.open(ЛИСТ).convert('RGB'), dtype=np.uint8)
л = a.astype(np.float32).mean(2)
print('лист %dx%d' % (a.shape[1], a.shape[0]))

# 1. замена по окрестностям целей против медианы по всему кадру — обязана быть равной
маска, блобов = ч.детектор(a)
t0 = time.perf_counter(); быстро = ч.заменить(a, маска); т_быстро = time.perf_counter() - t0
t0 = time.perf_counter()
эталон = a.copy()
for к in range(3):
    эталон[..., к] = np.where(маска, nd.median_filter(a[..., к], size=ч.ОКНО, mode='nearest'),
                              a[..., к])
т_эталон = time.perf_counter() - t0
print('замена: по окрестностям %.1f с против кадра %.1f с · побитово равна %s · макс Δ %d'
      % (т_быстро, т_эталон, bool((быстро == эталон).all()),
         int(np.abs(быстро.astype(int) - эталон.astype(int)).max())))

# 2. оба прохода приёмки
вых, отчёт, с = ч.почистить(a)
print('проходы:', ' · '.join('%s: %d блобов / %d px' % и for и in отчёт), '· %.1f с' % с)

# 3. сколько крапин видит тот же детектор после чистки
_, б_после = ч.детектор(вых)
print('тем же «кольцом» после чистки: %d блобов против %d (%.0f %% осталось)'
      % (б_после, блобов, 100.0 * б_после / max(1, блобов)))

# 4. сохранность тёмной графики: где база тёмная (ресницы, контуры, волосы), менять нечем
база = nd.median_filter(л, size=ч.ОКНО, mode='nearest')
д = np.abs(вых.astype(np.int16) - a.astype(np.int16)).max(2)
изменено = д > 0
for имя, зона in (('светлая база (>150)', база > 150),
                  ('средняя 60..150', (база > 60) & (база <= 150)),
                  ('тёмная база (<=60)', база <= 60)):
    в = int(зона.sum())
    затронуто = изменено & зона
    print('  %-22s %6.1f %% кадра · изменено %6.4f %% его · средн|Δ| по изменённым %.1f'
          % (имя, 100.0 * в / база.size, 100.0 * затронуто.sum() / max(1, в),
             float(д[затронуто].mean()) if затронуто.any() else 0.0))

# 5. стадия как её зовёт конвейер
with tempfile.TemporaryDirectory() as t:
    флоск = os.path.join(t, 'copy_flat.png')
    факт = os.path.join(t, 'copy.png')
    shutil.copy(ЛИСТ, флоск)
    shutil.copy(ЛИСТ, факт)
    б, п, с = ч.чистить_файлы(флоск, факт)
    равны = bool((np.asarray(Image.open(флоск), np.uint8) ==
                  np.asarray(Image.open(факт), np.uint8)).all())
    print('чистить_файлы: блобов %d · пикселей %d · %.1f с · плоский совпал с фактурным: %s'
          % (б, п, с, равны))
    б2, п2, с2 = ч.чистить_файлы(флоск, None, имена=('кольцо',))
    print('второй прогон тем же проходом: блобов %d · пикселей %d · %.1f с (идемпотентность)'
          % (б2, п2, с2))
