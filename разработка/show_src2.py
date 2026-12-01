# -*- coding: utf-8 -*-
"""Печатает исходники выбранных функций движка в файл (консоль Windows ломает кириллицу).

    python show_src2.py "укладка:_ровнять,_шов" "быстро:обложить,зажать"
    python show_src2.py "укладка"        # весь модуль
"""

import io
import os
import re
import sys

ИЗ = r'E:\Neural\aibrush-opt\движок\кисть'
ВЫХОД = r'E:\Neural\aibrush-opt\разработка\out\show_src.txt'

выход = []


def найти_функцию(с, имя):
    for n, л in enumerate(с, 1):
        if re.match(r'\s*def ' + re.escape(имя) + r'\b', л):
            начало = n
            отступ = len(л) - len(л.lstrip())
            конец = n
            for k in range(начало, len(с)):
                л2 = с[k]
                if л2.strip() == '' or л2.lstrip().startswith('#'):
                    continue
                св = len(л2) - len(л2.lstrip())
                if св <= отступ and not л2.lstrip().startswith(('@', ')', ']', '}')):
                    break
                конец = k
            return начало, конец
    return None, None


def вывести_модуль(мод, имена=None):
    путь = os.path.join(ИЗ, мод + '.py')
    if not os.path.exists(путь):
        выход.append('нет модуля %s' % путь)
        return
    с = io.open(путь, encoding='utf-8').read().split('\n')
    if not имена:
        выход.append('=== %s.py (%d строк) ===' % (мод, len(с)))
        for n, л in enumerate(с, 1):
            выход.append('%5d %s' % (n, л.rstrip()))
        выход.append('')
        return
    for имя in имена:
        начало, конец = найти_функцию(с, имя)
        if начало is None:
            выход.append('=== %s.py: %s — нет ===' % (мод, имя))
            continue
        выход.append('=== %s.py:%d  %s  (строки %d..%d) ==='
                     % (мод, начало, имя, начало, конец + 1))
        for n in range(начало - 1, конец + 1):
            выход.append('%5d %s' % (n + 1, с[n].rstrip()))
        выход.append('')


запросы = sys.argv[1:]
тек_mod = None
for кусок in запросы:
    мод, имена = кусок, []
    if ':' in кусок:
        мод, стр = кусок.split(':', 1)
        имена = [и.strip() for и in стр.split(',') if и.strip()]
    вывести_модуль(мод.strip(), имена)

текст = '\n'.join(выход)
os.makedirs(os.path.dirname(ВЫХОД), exist_ok=True)
io.open(ВЫХОД, 'w', encoding='utf-8', newline='\n').write(текст)
print('→ %s (%d строк)' % (ВЫХОД, len(выход)))
