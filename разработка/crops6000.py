# -*- coding: utf-8 -*-
"""Кропы 1:1 с большого листа, чтобы смотреть глазами, а не по обзорной уменьшалке."""

import os
# Временной каталог разработки: раньше здесь был жёстко прописан путь конкретной
# машины; теперь — система. (для воспроизведения замеров без личных путей)
import tempfile as _tf
_TEMP = os.path.join(_tf.gettempdir(), 'opencode')
import os
import sys

from PIL import Image

Image.MAX_IMAGE_PIXELS = None

Б = os.path.join(_TEMP, 'bench-fork')
ИМЯ = sys.argv[1] if len(sys.argv) > 1 else 'copy.png'
im = Image.open(os.path.join(Б, 'full6000', ИМЯ))
W, H = im.size
ВЫХОД = os.path.join(Б, 'crops6000')
os.makedirs(ВЫХОД, exist_ok=True)

for метка, (cx, cy) in {
        'центр': (0.50, 0.50),
        'левый-верх': (0.22, 0.28),
        'правый-низ': (0.78, 0.72),
}.items():
    box = (int(cx * W - 480), int(cy * H - 320), int(cx * W + 480), int(cy * H + 320))
    im.crop(box).save(os.path.join(ВЫХОД, '%s_11.png' % метка))
im.resize((1500, int(H * 1500.0 / W)), Image.LANCZOS).save(os.path.join(ВЫХОД, 'лист_1500.png'))
print('кропы →', ВЫХОД, '· лист', im.size)
