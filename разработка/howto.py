# -*- coding: utf-8 -*-
"""Что в движке лежит «из коробки»: примеры, «рука», начало README_ПОЛЬЗОВАНИЕ.

Пишем в файл: консоль Windows ломает кириллицу.
"""
import glob
import io
import os

ЗДЕСЬ = r'E:\Neural\aibrush-opt\движок'
ВЫХОД = r'E:\Neural\aibrush-opt\разработка\out\howto.txt'

стр = []
for папка in ('примеры', 'рука'):
    стр.append('=== %s ===' % папка)
    for п in sorted(glob.glob(os.path.join(ЗДЕСЬ, папка, '*'))):
        метка = '%6s' % ('dir' if os.path.isdir(п) else '%d КБ' % (os.path.getsize(п) / 1024))
        стр.append('  %-40s %s' % (os.path.basename(п), метка))
    стр.append('')

с = io.open(os.path.join(ЗДЕСЬ, 'README_ПОЛЬЗОВАНИЕ.md'), encoding='utf-8').read().split('\n')
стр.append('=== README_ПОЛЬЗОВАНИЕ.md, строки 1..70 ===')
стр += с[:70]

текст = '\n'.join(стр)
io.open(ВЫХОД, 'w', encoding='utf-8', newline='\n').write(текст)
print(текст[:5000])
