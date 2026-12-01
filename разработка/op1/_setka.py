# -*- coding: utf-8 -*-
"""Кроп с координатной сеткой: читаю координаты деталей (лицо, кисти) с образца."""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import op                                                     # noqa: E402

обл = tuple(int(v) for v in sys.argv[1:5]) if len(sys.argv) > 4 else (560, 380, 800, 800)
шаг = int(sys.argv[5]) if len(sys.argv) > 5 else 20
src = op.source()
x0, y0, x1, y1 = обл
к = Image.fromarray((src * 255).astype(np.uint8)).convert('RGB').crop(обл)
масштаб = 2
к = к.resize((к.width * масштаб, к.height * масштаб), Image.LANCZOS)
рис = ImageDraw.Draw(к)
for x in range(обл[0] + (шаг - обл[0] % шаг) % шаг, обл[2], шаг):
    sx = (x - x0) * масштаб
    рис.line([(sx, 0), (sx, к.height)], fill=(255, 80, 80) if x % 100 == 0 else (255, 200, 200))
    if x % (шаг * 5) == 0:
        рис.text((sx + 2, 2), str(x), fill=(200, 0, 0))
for y in range(обл[1] + (шаг - обл[1] % шаг) % шаг, обл[3], шаг):
    sy = (y - y0) * масштаб
    рис.line([(0, sy), (к.width, sy)], fill=(80, 80, 255) if y % 100 == 0 else (200, 200, 255))
    if y % (шаг * 5) == 0:
        рис.text((2, sy + 2), str(y), fill=(0, 0, 200))
отв = os.path.join(op.РАБОТА, 'сетка_%d_%d.png' % (обл[0], обл[1]))
к.save(отв)
print('→', отв)
