# -*- coding: utf-8 -*-
"""Сколько ВРЕМЕНИ (не вызовов) стоит `быстро.*` и мелкие численники — заявка на п.3/п.4.

Старый профиль (45 % укладка, 28 % «наш скрипт», 130 815 resize) снят на движке ДО Rust-ядер
и до E-3 (`быстро.py`) и до `--без-обзора`. Здесь — заново, на текущем конвейере:

    python probe_bystro_time.py            # лист 700 px, seed 5, этапы 1234, --fast

Что меряет:
  * каждое `быстро.<функция>` — зовы, сумму времени, медиану/сумму объёма аргумента;
  * `борозда.профиль_борозд`, `борозда.тон_борозды` — то же (кандидаты под numba/Cython);
  * PIL: `Image.fromarray` / `.resize` — попадают ли они вообще в конвейер без обзора;
  * фон: полная стена прогона, чтобы выразить всё в процентах листа.
"""
import functools
import os
import statistics
import sys
import time

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)
sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))
sys.path.insert(0, os.path.join(ЗДЕСЬ, 'windll_patch'))

import native                                          # noqa: E402
native.поставить()

from кисть import быстро, борозда, глаз                # noqa: E402
from PIL import Image                                  # noqa: E402

МЕРЫ = {}


def завязать(модуль, имя, поле=None):
    родное = getattr(модуль, имя, None)
    if родное is None:
        return False

    @functools.wraps(родное)
    def обёртка(*а, **кт):
        т0 = time.perf_counter()
        ответ = родное(*а, **кт)
        т = time.perf_counter() - т0
        объём = 0
        if поле is not None and len(а) > поле and hasattr(а[поле], 'shape'):
            объём = int(np.prod(а[поле].shape))
        с = МЕРЫ.setdefault('%s.%s' % (модуль.__name__.split('.')[-1], имя),
                            {'т': [], 'зов': 0, 'пикс': []})
        с['т'].append(т)
        с['зов'] += 1
        if объём:
            с['пикс'].append(объём)
        return ответ

    setattr(модуль, имя, обёртка)
    return True


for имя in ('зажать', 'обложить', 'общая', 'смесь', 'нормаль'):
    завязать(быстро, имя, поле=0)
for имя in ('профиль_борозд', 'тон_борозды'):
    завязать(борозда, имя, поле=None)

# PIL: видно ли его в конвейере без обзора
Пил = {'fromarray': 0, 'resize': 0}
_родное_fromarray = Image.fromarray.__func__ if hasattr(Image.fromarray, '__func__') else Image.fromarray


def _fromarray(*а, **кт):
    Пил['fromarray'] += 1
    return _родное_fromarray(*а, **кт)


Image.fromarray = staticmethod(_fromarray) if hasattr(Image.fromarray, '__func__') else _fromarray
_родный_resize = Image.Image.resize


def _resize(self, *а, **кт):
    Пил['resize'] += 1
    return _родный_resize(self, *а, **кт)


Image.Image.resize = _resize

if __name__ == '__main__':
    т0 = time.perf_counter()
    sys.argv = ['paint_copy2.py', '--src',
                os.path.join(ЗДЕСЬ, 'out', 'source',
                             '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png'),
                '--out', os.path.join(ЗДЕСЬ, 'out', '_bystro'), '--side', '700', '--seed', '5',
                '--stages', '1234', '--fast', '--без-обзора']
    import paint_copy2
    paint_copy2.main()
    стена = time.perf_counter() - т0

    print('\nпрогон 700 px: стена %.1f с · PIL: fromarray %d, resize %d'
          % (стена, Пил['fromarray'], Пил['resize']))
    print('%-28s %8s %9s %8s %10s %8s' % ('функция', 'зовов', 'сумма с', '% листа',
                                           'медиана мкс', 'пикселей'))
    итог = 0
    for имя, с in sorted(МЕРЫ.items(), key=lambda kv: -sum(kv[1]['т'])):
        сума = sum(с['т'])
        итог += сума
        медиана = 1e6 * statistics.median(с['т']) if с['т'] else 0
        пикс = int(statistics.median(с['пикс'])) if с['пикс'] else 0
        print('%-28s %8d %9.3f %7.1f%% %10.1f %8d'
              % (имя, с['зов'], сума, 100 * сума / стена, медиана, пикс))
    print('%-28s %8s %9.3f %7.1f%%' % ('ИТОГО обёрнутых', '', итог, 100 * итог / стена))
