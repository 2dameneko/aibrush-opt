# -*- coding: utf-8 -*-
"""Сколько времени в обвязках native.py — Python, а сколько — само Rust-ядро.

cProfile время ctypes-вызова (C-функции) записывает на вызывающую Python-функцию, поэтому
tottime `_ровнять`/`_сплошь` нельзя читать как «это Python». Здесь каждый экспорт kistbox
оборачивается таймером: суммарное время внутри ядра против суммарного времени прогона.
Прогон — рецепт 700 px.
"""
import ctypes
import os
import sys
import time

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)

import native                                       # noqa: E402

б = native.б
ЯДРА = [и for и in dir(б) if not и.startswith('_') and callable(getattr(б, и))]
ВРЕМЯ, ЗОВЫ = {}, {}


class Таймер:
    def __init__(self, имя, ф):
        self.имя, self.ф = имя, ф

    def __call__(self, *а):
        т0 = time.perf_counter()
        try:
            return self.ф(*а)
        finally:
            ВРЕМЯ[self.имя] = ВРЕМЯ.get(self.имя, 0.0) + (time.perf_counter() - т0)
            ЗОВЫ[self.имя] = ЗОВЫ.get(self.имя, 0) + 1


таймеры = {}
for и in ЯДРА:
    ф = getattr(б, и)
    т = Таймер(и, ф)
    setattr(б, и, т)
    таймеры[и] = т

import paint_copy2 as pc                            # noqa: E402

native.поставить()          # подмены цепляются уже к засвеченным ядрам

ист = os.path.join(ЗДЕСЬ, 'out', 'source',
                   '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')
sys.argv = ['x', '--src', ист, '--out', os.path.join(ЗДЕСЬ, 'out', '_tightime'),
            '--side', '700', '--seed', '5', '--stages', '1234', '--fast']
т0 = time.perf_counter()
pc.main()
всего = time.perf_counter() - т0

print('\nядро внутри Rust: всего %.2f с из %.2f с прогона (%.0f %%)'
      % (sum(ВРЕМЯ.values()), всего, 100 * sum(ВРЕМЯ.values()) / всего))
for и, в in sorted(ВРЕМЯ.items(), key=lambda kv: -kv[1])[:18]:
    print('  %-28s %7.3f с  %7d зовов' % (и, в, ЗОВЫ[и]))
