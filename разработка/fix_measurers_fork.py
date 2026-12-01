# -*- coding: utf-8 -*-
"""Чинит `пересчитать` в ряды/фактура/калибровка: `fork` → `_процессы.пул()` (fork на POSIX, spawn на Windows).

На Windows `spawn`: задачи — tuple чисел/строк и модульные `_узел`, pickle подходит; подложки
каждому процессу строятся заново внутри (память родителя не наследуется).
"""

import io

ПУТЬ = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   'движок', 'кисть') + os.sep

СЛУЧАИ = [
    ('ряды.py', "    with mp.get_context('fork').Pool(процессов) as пул:\n"
                 "        числа = пул.map(_узел, задачи, chunksize=4)"),
    ('фактура.py', "    with mp.get_context('fork').Pool(процессов) as пул:\n"
                    "        числа = пул.map(_узел, задачи, chunksize=2)"),
    ('калибровка.py', "    with mp.get_context('fork').Pool(процессов) as пул:\n"
                     "        числа = пул.map(_узел, задачи, chunksize=8)"),
]

ПОДСУП = [('ряды.py', 'chunksize=4'), ('фактура.py', 'chunksize=2'), ('калибровка.py', 'chunksize=8')]

for (файл, старый), (_, чанк) in zip(СЛУЧАИ, ПОДСУП):
    путь = ПУТЬ + файл
    т = io.open(путь, encoding='utf-8').read()
    if "get_context('fork')" not in т:
        print(файл, '— уже исправлено?')
        continue
    новый = ("    from . import _процессы\n"
             "    with _процессы.пул(процессов) as пул:\n"
             "        числа = пул.map(_узел, задачи, chunksize=%s)" % чанк.split('=')[1])
    т = т.replace(старый, новый, 1)
    io.open(путь, 'w', encoding='utf-8', newline='\n').write(т)
    print(файл, 'исправлен')
