# -*- coding: utf-8 -*-
"""убрать_точки.py — точечное подавление мелких тёмных крапин в ИСХОДНИКЕ.

Зачем: живопись честно копирует крапины исходника (этап «письмо» перерисовывает их
маленькими тёмными мазками). Убирать их в готовом листе поздно — надо в источнике.

Не размывает кадр: трогает только изолированные мелкие блобы, которые темнее локальной
медианы на DARK и занимают до MAX_PX пикселей; такие пиксели заменяются локальной
медианой (гладкий цвет вокруг), всё остальное остаётся байт в байт.

    python -X utf8 убрать_точки.py --src исходник.png --out чистый.png
    python -X utf8 убрать_точки.py --src ... --out ... --dark 18 --max-px 16 --окно 9
"""
import argparse
import os

import numpy as np
from PIL import Image
from scipy import ndimage as nd


def главное():
    а = argparse.ArgumentParser()
    а.add_argument('--src', required=True)
    а.add_argument('--out', required=True)
    а.add_argument('--dark', type=float, default=18.0, help='насколько темнее локальной медианы')
    а.add_argument('--max-px', type=int, default=16, help='макс площадь крапины, px')
    а.add_argument('--окно', type=int, default=9, help='окно локальной медианы, px')
    о = а.parse_args()

    im = Image.open(о.src).convert('RGB')
    a = np.asarray(im, dtype=np.uint8)
    L = a.astype(np.float32).mean(2)
    база = nd.median_filter(L, size=о.окно, mode='nearest')
    маска = (база - L) > о.dark
    метки, n = nd.label(маска)
    if n:
        площ = np.bincount(метки.ravel())
        берём = (площ >= 1) & (площ <= о.max_px)
        берём[0] = False
        целим = np.isin(метки, np.where(берём)[0])
    else:
        целим = np.zeros_like(маска)

    # цвет замены — медиана по каналам в том же окне (гладкая локальная краска)
    чистый = a.copy()
    for к in range(3):
        м = nd.median_filter(a[..., к], size=о.окно, mode='nearest')
        чистый[..., к] = np.where(целим, м, a[..., к])

    Image.fromarray(чистый).save(о.out, compress_level=6)
    print('крапин найдено: %d · удалено пикселей: %d (%.4f %% кадра)'
          % (int(берём.sum()) if n else 0, int(целим.sum()),
             100.0 * целим.mean()))
    print('записан', о.out)


if __name__ == '__main__':
    главное()