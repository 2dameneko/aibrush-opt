# -*- coding: utf-8 -*-
"""Контуры ФОРМ поверх готового снимка — смотрю, куда реально легли массы."""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import op                                                     # noqa: E402

имя = sys.argv[1] if len(sys.argv) > 1 else 's2.png'
к = Image.open(os.path.join(op.РАБОТА, имя)).convert('RGB')
W, H = к.size
рис = ImageDraw.Draw(к)
цвета = {'береста': (255, 0, 0), 'лес': (0, 200, 0), 'снег_низ': (0, 255, 255), 'шапка': (255, 255, 0),
         'лицо': (255, 0, 255), 'ухо': (180, 0, 255), 'волосы': (0, 128, 255), 'шарф': (0, 255, 0),
         'шуба': (255, 128, 0), 'снег_плечи': (255, 255, 255)}
for имя_об, контуры in op.ФОРМЫ.items():
    for п in контуры:
        рис.polygon([tuple(p) for p in п], outline=цвета[имя_об], width=3)
    рис.text((контуры[0][0][0] + 4, контуры[0][0][1]), имя_об, fill=цвета[имя_об])
отв = os.path.join(op.РАБОТА, имя.replace('.png', '_формы.png'))
к.save(отв)
print('→', отв, '%dx%d' % (W, H))
