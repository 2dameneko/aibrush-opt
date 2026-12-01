# -*- coding: utf-8 -*-
"""Печатает строки модуля движка в файл (кириллица в консоли Windows ломается).

    python look.py ядра 55 100
    python look.py укладка 2145 2260
"""
import io
import os
import sys

ИЗ = r'E:\Neural\aibrush-opt\движок\кисть'
ВЫХОД = r'E:\Neural\aibrush-opt\разработка\out\look.txt'

мод = sys.argv[1]
нач = int(sys.argv[2]) if len(sys.argv) > 2 else 1
кон = int(sys.argv[3]) if len(sys.argv) > 3 else 0

с = io.open(os.path.join(ИЗ, мод + '.py'), encoding='utf-8').read().split('\n')
кон = кон or len(с)
выход = ['=== %s.py %d..%d (всего %d) ===' % (мод, нач, кон, len(с))]
for n in range(нач - 1, min(кон, len(с))):
    выход.append('%5d %s' % (n + 1, с[n].rstrip()[:160]))
io.open(ВЫХОД, 'w', encoding='utf-8', newline='\n').write('\n'.join(выход))
print('→', ВЫХОД)
