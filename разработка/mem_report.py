# -*- coding: utf-8 -*-
"""Отчёт по файлу замеров памяти (csv от watch_mem.ps1): пик рабочего набора и приватных страниц.

Числа в csv пишутся с локальным разделителем (пробел/запятая), поэтому парсим грубо.
ВЫХОД — файл: консоль Windows ломает кириллицу.
"""

import os
# Временной каталог разработки: раньше здесь был жёстко прописан путь конкретной
# машины; теперь — система. (для воспроизведения замеров без личных путей)
import tempfile as _tf
_TEMP = os.path.join(_tf.gettempdir(), 'opencode')
import io
import re
import sys

ВХОД = sys.argv[1] if len(sys.argv) > 1 else (
    os.path.join(_TEMP, 'bench-fork\\full6000_peak.csv'))


def число(s):
    s = re.sub(r'[^\d.,\-]', '', s)
    if ',' in s and '.' in s:
        s = s.replace(',', '')
    elif ',' in s:
        s = s.replace(',', '.')
    return float(s) if s else 0.0


строки = []
for строка in io.open(ВХОД, encoding='utf-8', errors='replace').read().split('\n'):
    if not строка.strip() or строка.startswith('sec'):
        continue
    ч = [число(x) for x in строка.split(';') if x.strip()]
    if len(ч) >= 3:
        строки.append(ч)

рс = [x[1] for x in строки]
пр = [x[2] for x in строки]
вв = [x[3] for x in строки] if len(строки[0]) > 3 else [0.0] * len(строки)
стр = []
стр.append('файл: %s' % ВХОД)
стр.append('точек: %d · наблюдалось %.0f с' % (len(строки), строки[-1][0]))
стр.append('рабочий набор: первый %.2f ГБ · пик %.2f ГБ · последний %.2f ГБ'
           % (рс[0] / 1024, max(рс) / 1024, рс[-1] / 1024))
стр.append('приватные:     первый %.2f ГБ · пик %.2f ГБ · последний %.2f ГБ'
           % (пр[0] / 1024, max(пр) / 1024, пр[-1] / 1024))
стр.append('процессора:    %.0f с за %.0f с стенки (в среднем %.2f ядра)'
           % (вв[-1], строки[-1][0], вв[-1] / max(строки[-1][0], 1)))
шаг = max(1, len(строки) // 14)
стр.append('приватные, ГБ, с ходу в конец: ' + ' '.join('%.1f' % (пр[i] / 1024)
                                                        for i in range(0, len(строки), шаг)))
текст = '\n'.join(стр)
io.open(r'E:\Neural\aibrush-opt\разработка\out\mem_report.txt', 'w',
        encoding='utf-8', newline='\n').write(текст)
print(текст)
