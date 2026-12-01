# -*- coding: utf-8 -*-
"""Печатает константы движка по имени (кириллица в консоли Windows ломается)."""

import io
import re
import sys

ИЗ = r'E:\Neural\aibrush-opt\движок\кисть'
ВЫХОД = r'E:\Neural\aibrush-opt\разработка\out\show_const.txt'

имена = [и.strip() for и in sys.argv[1:]]
выход = []
for мод in ('укладка', 'краска'):
    путь = '%s\\%s.py' % (ИЗ, мод)
    try:
        с = io.open(путь, encoding='utf-8').read().split('\n')
    except OSError:
        continue
    for имя in имена:
        for n, л in enumerate(с, 1):
            if re.match(r'\s*%s\s*=' % re.escape(имя), л):
                выход.append('%s.py:%d  %s' % (мод, n, л.rstrip()))
                # блок продолжения
                отступ = len(л) - len(л.lstrip())
                for k in range(n, min(n + 6, len(с))):
                    л2 = с[k]
                    if not л2.strip():
                        continue
                    св = len(л2) - len(л2.lstrip())
                    if св < отступ:
                        break
                    выход.append('       %s' % л2.rstrip())
                break

текст = '\n'.join(выход)
io.open(ВЫХОД, 'w', encoding='utf-8', newline='\n').write(текст)
print('→ %s (%d)' % (ВЫХОД, len(выход)))
