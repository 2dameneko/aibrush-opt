# -*- coding: utf-8 -*-
"""Оригинал с координатной сеткой — по ней задаю полигоны объектов."""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import op                                                    # noqa: E402

src = op.source()
H, W = src.shape[:2]
im = Image.fromarray((src * 255).astype(np.uint8)).convert('RGB')
д = ImageDraw.Draw(im)
for x in range(0, W, 100):
    д.line([(x, 0), (x, H)], fill=(255, 0, 0), width=1)
    д.text((x + 2, 2), str(x), fill=(255, 0, 0))
for y in range(0, H, 100):
    д.line([(0, y), (W, y)], fill=(255, 0, 0), width=1)
    д.text((2, y + 2), str(y), fill=(255, 0, 0))
im.save(os.path.join(op.РАБОТА, 'сетка.png'))
print(W, H)
