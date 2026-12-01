# -*- coding: utf-8 -*-
"""Топ функций по времени из cProfile-стата (движок + наш рецепт)."""

import pstats
import sys

путь = sys.argv[1] if len(sys.argv) > 1 else 'p700.stats'
п = pstats.Stats(путь)
п.sort_stats('cumulative')
print('=== по cumtime (топ 28) ===')
п.print_stats(28)
п.sort_stats('tottime')
print('\n=== по tottime (топ 18) ===')
п.print_stats(18)
