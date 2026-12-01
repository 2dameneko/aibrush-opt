# -*- coding: utf-8 -*-
"""Чистка опечаток в JOURNAL.md, которые появились от записи через cmd (escape-последовательности).

    python -X utf8 op1\\_чистка.py
"""
import io
import os

путь = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'JOURNAL.md')
ПОДМЕНЫ = [
    ('2764 отката — все редкий:рвёт\n  (2481 из 2764), редкий:обмен 209, редкий:мяг 74, '
     'редкий:обмен, редкий:мяг.',
     '2764 отката: редкий:рвёт 2481 (89 %), редкий:обмен 209, редкий:мяг 74.'),
    ('в rhiv_*', 'в arhiv_*'),
    ('буфер был \nx + n0', 'буфер был nx + n0'),
    ('erify_spolsh.py', 'verify_spolsh.py'),
]

т = io.open(путь, encoding='utf-8').read()
было = len(т)
не_найдено = []
для_a, на_b = '', ''
num = 0
for для_a, на_b in ПОДМЕНЫ:
    if для_a in т:
        num += 1
        т = т.replace(для_a, на_b)
    else:
        не_найдено.append(для_a[:30])
io.open(путь, 'w', encoding='utf-8').write(т)
print('подменено %d из %d, длина %d → %d; не найдено: %s'
      % (num, len(ПОДМЕНЫ), было, len(т), не_найдено))
