# -*- coding: utf-8 -*-
"""Работают ли инструменты «знать до кладки» на Windows: где они зовут процессы (fork).

Пишем в файл: консоль Windows ломает кириллицу.
"""
import io
import re

КИСТЬ = r'E:\Neural\aibrush-opt\движок\кисть'
ВЫХОД = r'E:\Neural\aibrush-opt\разработка\out\multiproc.txt'

ИЩЕМ = re.compile(r'get_context|Pool\(|можно\(|\bfork\b|spawn|ОдноЯдро|одно ядро|'
                  r'без ядр|import ядра|from \.ядра|from \.плитки')

стр = []
for имя in ('перебор.py', 'предел.py', 'ряды.py', 'варианты.py', 'фактура.py',
            'калибровка.py', 'альбом.py', 'плитки.py', 'холст.py', 'встреча.py'):
    try:
        с = io.open(КИСТЬ + '\\' + имя, encoding='utf-8').read().split('\n')
    except FileNotFoundError:
        continue
    найдено = ['%4d %s' % (n, строка.strip()[:110])
               for n, строка in enumerate(с, 1) if ИЩЕМ.search(строка) and not строка.lstrip().startswith('#')]
    стр.append('=== %s (%d строк) ===' % (имя, len(с)))
    стр += найдено[:14]
    стр.append('')

текст = '\n'.join(стр)
io.open(ВЫХОД, 'w', encoding='utf-8', newline='\n').write(текст)
print(текст)
