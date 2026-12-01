# -*- coding: utf-8 -*-
"""Смотрим оригинал: сетка мест + средний цвет каждого, и кропы, которые буду писать."""
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import op                                                    # noqa: E402

src = op.source()
H, W = src.shape[:2]
print('оригинал %d×%d' % (W, H))

# сетка 8×6: средний цвет клетки и тон
for iy in range(6):
    строка = []
    for ix in range(8):
        x = (ix + 0.5) * W / 8; y = (iy + 0.5) * H / 6
        c = op.пятно(src, x, y, 25)
        строка.append('%3d,%3d,%3d' % tuple((c * 255).round().astype(int)))
    print('y=%4d  ' % (iy * H / 6) + ' | '.join(строка))

МЕСТА = {   # доля ширины/высоты, радиус в долях
    'лицо': (0.42, 0.58, 0.13),
    'глаза_губы': (0.42, 0.63, 0.10),
    'шапка': (0.30, 0.20, 0.15),
    'волосы': (0.40, 0.45, 0.11),
    'дерево': (0.75, 0.50, 0.15),
    'дерево_дырка': (0.83, 0.17, 0.10),
    'фон_лес': (0.12, 0.40, 0.13),
    'снег_низ': (0.20, 0.86, 0.12),
    'шуба': (0.42, 0.86, 0.13),
    'снег_на_плечах': (0.30, 0.73, 0.10),
}
МЕСТА = {k: (v[0] * W, v[1] * H, v[2] * min(W, H)) for k, v in МЕСТА.items()}
for имя, (cx, cy, r) in МЕСТА.items():
    x0, y0 = int(max(0, cx - r)), int(max(0, cy - r))
    x1, y1 = int(min(W, cx + r)), int(min(H, cy + r))
    Image.fromarray((src[y0:y1, x0:x1] * 255).astype(np.uint8)).resize(
        (440, int(440 * (y1 - y0) / (x1 - x0))), Image.LANCZOS).save(
        os.path.join(op.РАБОТА, 'src_' + имя + '.png'))
    print('%-18s среднее %s · область (%d, %d, %d, %d)' % (
        имя, tuple((op.пятно(src, cx, cy, r * 0.6) * 255).round().astype(int)), x0, y0, x1, y1))
