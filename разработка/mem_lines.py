# -*- coding: utf-8 -*-
"""Печать массиво-заводящих строк холста в файл (консоль Windows ломает кириллицу)."""
import io
import re

ПУТЬ = r'E:\Neural\aibrush-opt\движок\кисть\холст.py'
ВЫХОД = r'E:\Neural\aibrush-opt\разработка\out\mem_map.txt'

с = io.open(ПУТЬ, encoding='utf-8').read().split('\n')
интерес = re.compile(r'(покрытие|толщина|влажность|схват|пропуск|текучая|_цвет|рельеф|'
                     r'_копия|зерно|скотч|маска)\s*=|np\.(zeros|empty|full|ones)\(')
строки = []
for n, строка in enumerate(с, 1):
    if интерес.search(строка) and not строка.strip().startswith('#'):
        строки.append('%4d %s' % (n, строка.rstrip()[:150]))
io.open(ВЫХОД, 'w', encoding='utf-8', newline='\n').write('\n'.join(строки))
print('строк:', len(строки), '→', ВЫХОД)
