# -*- coding: utf-8 -*-
"""Проверка полигонов объектов: контуры ФОРМ поверх оригинала — правлю координаты глазами."""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import op                                                     # noqa: E402

src = op.source()
H, W = src.shape[:2]
im = Image.fromarray((src * 255).astype(np.uint8)).convert('RGB').resize((W * 2 // 3, H * 2 // 3), Image.LANCZOS)
к = ImageDraw.Draw(im)
k_ = 2 / 3.0
цвета = {'береста': (255, 0, 0), 'лес': (0, 200, 0), 'снег_низ': (0, 255, 255), 'шапка': (255, 255, 0),
         'лицо': (255, 0, 255), 'ухо': (128, 0, 255), 'волосы': (0, 128, 255), 'шарф': (0, 255, 0),
         'шуба': (255, 128, 0), 'снег_плечи': (255, 255, 255)}
for имя, контуры in op.ФОРМЫ.items():
    for п in контуры:
        к.polygon([(x * k_, y * k_) for x, y in п], outline=цвета[имя], width=3)
    к.text((контуры[0][0][0] * k_ + 4, контуры[0][0][1] * k_), имя, fill=цвета[имя])
im.save(os.path.join(op.РАБОТА, 'формы.png'))
print('формы →', os.path.join(op.РАБОТА, 'формы.png'))
