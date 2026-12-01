# -*- coding: utf-8 -*-
"""Сколько памяти держит холст: по каким слотам и какой ценой (байт на пиксель).

Считаем аналитически по коду движка: `Холст.__init__` заводит массивы слоя, а `_поле_слоя`
знает все слоты. При листе 6000×4496 (27 Мпикс) каждый лишний float32-канал — это 108 МБ.
"""
import io
import re
import sys

ЗДЕСЬ = r'E:\Neural\aibrush-opt\движок\кисть'

слоты = []
for имя in ('холст.py', 'слой.py'):
    путь = ЗДЕСЬ + '\\' + имя
    try:
        с = io.open(путь, encoding='utf-8').read().split('\n')
    except FileNotFoundError:
        continue
    for n, строка in enumerate(с, 1):
        if '_поле_слоя(' in строка:
            m = re.search(r"_поле_слоя\('([^']+)'", строка)
            if m:
                слоты.append((имя, n, m.group(1), строка.strip()[:90]))
print('слоты слоя (по объявлению):')
for имя, n, слот, строка in слоты:
    print('  %-12s %s:%d' % (слот, имя, n))

# где заводятся массивы: ищем np.zeros/empty/full с формой
print('\nзаведение массивов:')
for имя in ('холст.py', 'слой.py'):
    путь = ЗДЕСЬ + '\\' + имя
    try:
        с = io.open(путь, encoding='utf-8').read().split('\n')
    except FileNotFoundError:
        continue
    for n, строка in enumerate(с, 1):
        if re.search(r'np\.(zeros|empty|full|ones)\(', строка) and re.search(
                r'покрытие|толщина|влажность|схват|пропуск|текучая|цвет|рельеф|копия', строка):
            print('  %s:%d %s' % (имя, n, строка.strip()[:120]))
