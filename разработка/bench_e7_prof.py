# -*- coding: utf-8 -*-
"""Е-7: куда уходят секунды ГЛАВНОГО процесса при spawn-очереди — cProfile этапа 2 (1400 px, ядра=4)."""
import cProfile
import pstats
import io
import os
import time

import numpy as np

import paint_copy2 as P
from кисть import Холст

ИСТОЧНИК = os.path.join(os.path.dirname(os.path.abspath(P.__file__)),
                        'out', 'source', '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')

if __name__ == '__main__':
    P.включить_нативные()
    ядра = int(os.environ.get('KIST_BENCH_CORES', '4'))
    P.ПЛОТНОСТЬ, P.КИСТЬ, P.ПОРЯДОК = 2.0, 0.85, 'черед'
    src = P.load_source(ИСТОЧНИК, 1400)
    H, W = src.shape[:2]
    h = Холст(W, H, грунт=(214, 206, 193), px_на_мм=8.0, ядра=ядра, замер=False)
    rng = np.random.default_rng(11)
    P.stage_1(h, src, rng, W, H)
    h.подсушить(1.0)
    pr = cProfile.Profile()
    t0 = time.perf_counter()
    pr.enable()
    P.stage_2(h, src, rng, W, H)
    h.досчитать()
    pr.disable()
    print('этап2 под профилем: %.1f с (без ~63)' % (time.perf_counter() - t0), flush=True)
    s = io.StringIO()
    pstats.Stats(pr, stream=s).sort_stats('cumulative').print_stats(35)
    open(os.path.join('out', '_spawn', 'prof_stage2_c%d.txt' % ядра), 'w', encoding='utf-8').write(s.getvalue())
    print('профиль → out\\_spawn\\prof_stage2_c%d.txt' % ядра)
