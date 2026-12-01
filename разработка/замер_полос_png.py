# замеры: запись PNG реальными данными + счётчик мазков однопроцессного листа
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding='utf-8')
import numpy as np
from PIL import Image

import paint_copy2  # вставляет движок в sys.path                 # noqa: E402,F401
from кисть.холст import _писать_png

# 1) мазки однопроцессного листа 1400 (тот же рецепт, out\_big1400_c1\copy.jsonl)
н = 0
with open(r'out\_big1400_c1\copy.jsonl', encoding='utf-8') as ф:
    for стр in ф:
        д = json.loads(стр)
        if 'seed' in д and 'brush' in д:
            н += 1
print(f'однопроцессный лист 1400: мазков {н}')

# 2) запись PNG реальным содержимым: берём copy.png из сегодняшнего 4-полосного прогона
им = Image.open(r'out\_bands1400_n4\copy.png')
a = np.asarray(им)
print(f'copy.png: {a.shape} {a.dtype}')
if a.dtype == np.uint8:  # 8-битный → удваиваем как заготовку 16-битного
    a = (a.astype(np.uint16) * 257)
H, W = a.shape[:2]
т0 = time.perf_counter()
_писать_png(r'out\_замер_фазы\_real.png', H, W, 3, [a[y:min(H, y + 128)] for y in range(0, H, 128)])
print(f'_писать_png 1400×{H} реальными данными: {time.perf_counter() - т0:.2f} с ×2 файла = {(time.perf_counter() - т0) * 2:.1f} с на хвост')
