# -*- coding: utf-8 -*-
"""Мерки листа против образца: |dL*|, смещение по яркости, корреляция.

Двиковой `х.разность` мерит подписанный dL тона по окнам — за глобальную яркость его принимать
нельзя. Здесь просто: L* ЦИЕ от sRGB, поштучно по всем пикселям.

    python -X utf8 op1\\_mery.py s13.png s14.png
"""
import os
import sys

import numpy as np
from PIL import Image

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
РАБОТА = os.path.join(os.path.dirname(ЗДЕСЬ), 'out', 'op1')
ОРИГИНАЛ = os.path.join(os.path.dirname(РАБОТА), 'source',
                        '__paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')


def яркость(a):
    """sRGB 0..255 (В, Ш, 3) → L* ЦИЕ 0..100."""
    a = a.astype(np.float64) / 255.0
    y = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
    return np.where(y > 0.0031308, 1.055 * y ** (1 / 2.4) - 0.055, 12.92 * y) * 100.0


def цель(сторона):
    with Image.open(ОРИГИНАЛ) as имг:
        return яркость(np.asarray(имг.convert('RGB').resize((сторона, сторона * 3 // 4),
                                                            Image.LANCZOS)))


if __name__ == '__main__':
    листы = sys.argv[1:] or ['s14.png']
    for имя in листы:
        a = яркость(np.asarray(Image.open(os.path.join(РАБОТА, имя)).convert('RGB')))
        с = цель(a.shape[1])
        д = a - с
        print('%-12s |dL*| %5.2f  смещ %+6.2f  корр %.4f'
              % (имя, np.abs(д).mean(), д.mean(),
                 np.corrcoef(a.ravel(), с.ravel())[0, 1]), flush=True)
