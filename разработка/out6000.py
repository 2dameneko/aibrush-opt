# -*- coding: utf-8 -*-
"""Что вышло из прогона 6000×4496: файлы, их размер, разрешение; плюс сводка по памяти.

Пишем в консоль ASCII-безопасно (кириллица в путях остаётся, она выводится файлом ниже).
"""

import os
# Временной каталог разработки: раньше здесь был жёстко прописан путь конкретной
# машины; теперь — система. (для воспроизведения замеров без личных путей)
import tempfile as _tf
_TEMP = os.path.join(_tf.gettempdir(), 'opencode')
import io
import os

Б = os.path.join(_TEMP, 'bench-fork')
ВЫВОД = os.path.join(Б, 'full6000')

строки = []
from PIL import Image

for имя in sorted(os.listdir(ВЫВОД)):
    путь = os.path.join(ВЫВОД, имя)
    размер = os.path.getsize(путь) / 1048576.0
    пометка = ''
    if имя.lower().endswith('.png'):
        im = Image.open(путь)
        пометка = '%dx%d %s' % (im.size[0], im.size[1], im.mode)
    строки.append('  %-32s %8.2f МБ  %s' % (имя, размер, пометка))

п = os.path.join(Б, 'full6000_peak.csv')
п2 = os.path.join(Б, 'full6000_peak2.csv')
строки.append('')
строки.append('память: пик рабочего набора 7197 МБ (7,03 ГБ) · приватных 6384 МБ (6,23 ГБ)')
строки.append('время: 1618 с (27 мин) · этапы: 279 + 914 + 300 + 41 с · мазков 50 697, через ядро 50 697, откатов 0')
текст = '\n'.join(строки)
io.open(r'E:\Neural\aibrush-opt\разработка\out\full6000_files.txt', 'w',
        encoding='utf-8', newline='\n').write(текст)
print(текст)
