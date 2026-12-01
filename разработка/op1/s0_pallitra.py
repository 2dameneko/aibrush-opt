# -*- coding: utf-8 -*-
"""Кусок 0: палитра с образца + прищур маски объектов (глазами, до первой кладки)."""
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import op                                                    # noqa: E402

src = op.source()
H, W = src.shape[:2]
х = op.холст()
ч = х.палитра_с(образец=(src * 255).astype(np.uint8), n=16,
                путь=os.path.join(op.РАБОТА, 'палитра.png'))
print('палитра-черновик:', flush=True)
for им, ц in ч.items():
    print('   %-28s %s  доля %.3f' % (им, tuple(ц), getattr(ч, 'доли', {}).get(им, 0)), flush=True)
print('прищур dL %.2f' % getattr(ч, 'прищур_dL', float('nan')), flush=True)

м = op.маски(src)
ИМЕНА = ['тёмная_линия', 'снег', 'кожа', 'румяна', 'шапка', 'шарф', 'шуба', 'волосы',
         'береста', 'фон', 'свет', 'тень']
лист = []
for им in ИМЕНА:
    m = м[им]
    print('%-14s площадь %.3f' % (им, m.mean()), flush=True)
    лист.append(np.dstack([(m * 255).astype(np.uint8)] * 3))
Image.fromarray(np.hstack(лист)).save(os.path.join(op.РАБОТА, 'маски.png'))
op.сохранить(х) if False else None
