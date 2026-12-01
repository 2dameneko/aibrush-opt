# -*- coding: utf-8 -*-
"""Метрика сходства большого листа с оригиналом + проверка, масштабируются ли кисти с размером листа.

Сравниваем copy.png и оригинал, уменьшенные до 1500 px по широкой стороне: MAE и по каналам L.
Масштаб кистей: функции кш()/пл() в скрипте-рецепте.
"""

import os
# Временной каталог разработки: раньше здесь был жёстко прописан путь конкретной
# машины; теперь — система. (для воспроизведения замеров без личных путей)
import tempfile as _tf
_TEMP = os.path.join(_tf.gettempdir(), 'opencode')
import io
import re

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None

Б = os.path.join(_TEMP, 'bench-fork')
ИСХ = (r'E:\Neural\aibrush-opt\разработка\out\source\\'
       '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')

с = io.open(r'E:\Neural\aibrush-opt\разработка\paint_rust.py', encoding='utf-8').read()
стр = ['=== масштаб кистей/шага в рецепте ===']
for m in re.finditer(r'^(def (кш|пл)\(.*|^ *(кш|пл) = .*|^(СТОРОНА|SIDE|W|H) = .*|.*/1400.*|.*/ *side.*)$',
                     с, re.M):
    л = m.group(0).strip()
    if л:
        стр.append('  ' + л[:120])


def маленькое(путь, b=1500):
    im = Image.open(путь).convert('RGB')
    k = b / float(max(im.size))
    return np.asarray(im.resize((int(round(im.size[0] * k)), int(round(im.size[1] * k))),
                                Image.LANCZOS), np.float32)


стр.append('')
стр.append('=== сходень большого листа с оригиналом (1500 px, LANCZOS) ===')
a = маленькое(ИСХ)
b = маленькое(Б + r'\full6000\copy.png')
if a.shape != b.shape:
    h = min(a.shape[0], b.shape[0])
    w = min(a.shape[1], b.shape[1])
    a, b = a[:h, :w], b[:h, :w]
d = np.abs(a - b)
стр.append('  MAE по 8-битным каналам: %.2f · максимум %.0f · доля пикселей |Δ|>16: %.1f %%'
           % (d.mean(), d.max(), 100.0 * (d.max(axis=2) > 16).mean()))
L = lambda x: 0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2]
ла, лб = L(a), L(b)
стр.append('  светлота: оригинал %.1f..%.1f · лист %.1f..%.1f · MAE по L %.2f · корреляция %.4f'
           % (ла.min(), ла.max(), лб.min(), лб.max(), np.abs(ла - лб).mean(),
              float(np.corrcoef(ла.ravel(), лб.ravel())[0, 1])))
текст = '\n'.join(стр)
io.open(r'E:\Neural\aibrush-opt\разработка\out\full6000_metrics.txt', 'w',
        encoding='utf-8', newline='\n').write(текст)
print(текст)
