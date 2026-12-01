# -*- coding: utf-8 -*-
"""Оригинал и лист рядом: последняя сверка глазами."""
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import op                                                     # noqa: E402

лист = sys.argv[1] if len(sys.argv) > 1 else 's7.png'
а = Image.open(os.path.join(op.РАБОТА, 'src_1280.png')).convert('RGB')
б = Image.open(os.path.join(op.РАБОТА, лист)).convert('RGB')
полоса = 8
с = Image.new('RGB', (а.width + б.width + полоса, max(а.height, б.height)), (250, 250, 250))
с.paste(а, (0, 0))
с.paste(б, (а.width + полоса, 0))
отв = os.path.join(op.РАБОТА, 'сравнение.png')
с.save(отв)
print('→', отв, с.size)
