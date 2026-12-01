# -*- coding: utf-8 -*-
"""Живой smoke: подменить только `Струи.в_плёнку`, покрасить 200 px со сверкой каждого
вызова (`NATIVE_ПРОВЕРКА=1`) и печатать `native.отчёт()`."""
import os
import sys

os.environ['NATIVE_ПРОВЕРКА'] = '1'
ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)

import numpy as np                                                # noqa: E402
import native                                                     # noqa: E402
import paint_copy2 as pc                                          # noqa: E402

native.поставить(только=('плёнка',))
sys.argv = ['x', '--src', os.path.join(ЗДЕСЬ, 'out', 'source',
            '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png'),
            '--out', os.path.join(ЗДЕСЬ, 'out', '_plenka_smoke'),
            '--side', '200', '--seed', '5', '--stages', '1234', '--fast']
pc.main()
итог = native.отчёт()
плохо = {и: (в, п) for и, (в, п) in итог.items() if п}
print('\nsmoke итог:', итог)
if плохо:
    raise SystemExit('РАСХОЖДЕНИЯ: %s' % плохо)
print('в_плёнку побитово совпала на живом прогоне ✓')
