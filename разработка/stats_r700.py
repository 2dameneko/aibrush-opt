# -*- coding: utf-8 -*-
"""Топ горячего пути по tottime после этапа 2 (r700.stats): где остались секунды."""

import pstats

п = pstats.Stats('r700.stats')
п.sort_stats('tottime')
print('=== tottime (топ 40) ===')
п.print_stats(40)
п.sort_stats('cumulative')
print('\n=== cumulative (топ 20) ===')
п.print_stats(20)
