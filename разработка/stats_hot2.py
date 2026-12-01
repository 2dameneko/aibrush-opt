# -*- coding: utf-8 -*-
"""Профиль после всех ядер: топ по cumtime среди функций движка (только горячие)."""

import pstats
import sys

путь = sys.argv[1] if len(sys.argv) > 1 else 'r700b.stats'
п = pstats.Stats(путь)
п.sort_stats('cumulative')
print('=== cumtop (движок, >= 0.05 с) ===')
строки = []
for ключ, знач in п.stats.items():
    файл, стр, имя = ключ
    if знач[2] >= 0.05 and файл and 'кисть' in файл:
        строки.append((знач[2], знач[3], знач[0], файл.split('\\')[-1], стр, имя))
строки.sort(key=lambda x: -x[0])
for cum, tot, calls, файл, стр, имя in строки[:35]:
    print('%-8.2f %-8.3f %-6d %-16s %s:%s' % (cum, tot, calls, файл, имя, стр))