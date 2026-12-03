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
    а.add_argument('--элонгация', type=float, default=0.0,
                   help='не трогать блобы вытянутее этого (0 = выключено; 2.0 хранит ресницы)')
    а.add_argument('--отсечь_прицепленные', type=float, default=0.0,
                   help='не трогать блоб, если он часть тёмной компоненты больше его в N раз '
                        '(0 = выключено; 1.5 хранит края мазков и ресницы)')
    а.add_argument('--кольцо-светлое', type=float, default=0.0,
                   help='удалять блоб, если доля ярких пикселей в кольце вокруг него больше '
                        'этого (0 = выключено; 0.7 — «галочка на коже»)')
    а.add_argument('--кольцо-ширина', type=int, default=6,
                   help='ширина кольца вокруг блоба, px')
    а.add_argument('--яркий', type=float, default=150.0, help='порог «яркого» пикселя')
    а.add_argument('--мин-база', type=float, default=0.0,
                   help='чистить только там, где локальная медиана ярче этого '
                        '(0 = везде; 150 = кожа и светлые зоны, тёмное не трогаем)')
    а.add_argument('--структ-порог', type=float, default=6.0,
                   help='порог «широкой» тёмной маски для проверки прицепленности')
    о = а.parse_args()

    im = Image.open(о.src).convert('RGB')
    a = np.asarray(im, dtype=np.uint8)
    L = a.astype(np.float32).mean(2)
    база = nd.median_filter(L, size=о.окно, mode='nearest')
    маска = (база - L) > о.dark
    if о.мин_база > 0:
        маска &= база > о.мин_база
    метки, n = nd.label(маска)
    if n:
        площ = np.bincount(метки.ravel())
        берём = np.zeros(площ.size, bool)
        обj = nd.find_objects(метки)
        for i in range(1, n + 1):
            if not (1 <= площ[i] <= о.max_px):
                continue
            if о.элонгация and обj[i - 1] is not None:
                с = обj[i - 1]
                h = с[0].stop - с[0].start
                w = с[1].stop - с[1].start
                if max(h, w) / max(1, min(h, w)) > о.элонгация:
                    continue
            берём[i] = True
        if о.отсечь_прицепленные > 0:
            широкая = L < база - о.структ_порог
            шир_мет, _ = nd.label(широкая)
            ш_площ = np.bincount(шир_мет.ravel())
            # компонента широкой маски под каждым кандидатом — один проход ndimage
            idx = np.where(берём)[0]
            if len(idx):
                s = nd.maximum(шир_мет, метки, index=idx)
                s = np.atleast_1d(s)
                прицеп = np.array([ш_площ[int(x)] if x else 0 for x in s], dtype=np.float64)
                снять = прицеп > о.отсечь_прицепленные * площ[idx] + 2
                берём[idx[снять]] = False
        if о.кольцо_светлое > 0:
            ярко = (L > о.яркий).astype(np.float32)
            доля = nd.uniform_filter(ярко, size=2 * о.кольцо_ширина + 1, mode='nearest')
            инд = np.where(берём)[0]
            if len(инд):
                # среднее кольца по каждой метке — одним проходом (было: полный кадр
                # на каждый блоб, 13 минут на 11 Мпикселей)
                сум = np.bincount(метки.ravel(), weights=доля.ravel(), minlength=n + 1)
                берём[инд[сум[инд] / площ[инд] < о.кольцо_светлое]] = False
        целим = берём[метки]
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