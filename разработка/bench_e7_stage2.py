# -*- coding: utf-8 -*-
"""Е-7: чем ограничен выигрыш spawn — занятости воркеров (Σ секунд мазков из ответов) против
обвязки главного (`_отдать`/`_связать`/`_выдать`) и стены этапа. Этапы 2-3 рецепта 1400 px."""
import os
import sys
import time

import numpy as np

import paint_copy2 as P
from кисть import Холст
import кисть.ядра as Я

ИСТОЧНИК = os.path.join(os.path.dirname(os.path.abspath(P.__file__)),
                        'out', 'source', '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')

acc = dict(сек=0.0, отдать=0.0, выдать=0.0, связать=0.0, занятость={})
_о = Я.Ядра._ответ
_д = Я.Ядра._отдать
_в = Я.Ядра._выдать
_с = Я.Ядра._связать


def след(f, клыч):
    def обёртка(self, *а, **кв):
        t = time.perf_counter()
        try:
            return f(self, *а, **кв)
        finally:
            acc[клыч] += time.perf_counter() - t
    return обёртка


def след_ответ(f):
    def обёртка(self, м, ответ):
        acc['сек'] += ответ.get('сек', 0.0) or 0.0
        з = sum(1 for a in self._процессы if a[2] is not None)   # сколько работников занято в этот миг
        acc['занятость'][з] = acc['занятость'].get(з, 0) + 1
        return f(self, м, ответ)
    return обёртка


Я.Ядра._ответ = след_ответ(_о)
Я.Ядра._отдать = след(_д, 'отдать')
Я.Ядра._выдать = след(_в, 'выдать')
Я.Ядра._связать = след(_с, 'связать')

_ини = Я.Ядра.__init__


def _ини2(self, холст, ядра=None):
    _ини(self, холст, ядра)
    д = os.environ.get('KIST_SPAWN_DEPTH')
    if д and self._spawn:
        self._глубина = int(д)


Я.Ядра.__init__ = _ини2


def прогон(ядра, этапы=(2, 3)):
    for к in acc:
        acc[к] = 0.0 if к != 'занятость' else {}
    P.ПЛОТНОСТЬ, P.КИСТЬ, P.ПОРЯДОК = 2.0, 0.85, 'черед'
    src = P.load_source(ИСТОЧНИК, 1400)
    H, W = src.shape[:2]
    h = Холст(W, H, грунт=(214, 206, 193), px_на_мм=8.0, ядра=ядра, замер=False)
    rng = np.random.default_rng(11)
    P.stage_1(h, src, rng, W, H)
    h.подсушить(1.0)
    t2 = time.perf_counter()
    P.stage_2(h, src, rng, W, H)
    h.подсушить(1.0)
    h.досчитать()
    t3 = time.perf_counter()
    P.stage_3(h, src, rng, W, H)
    h.подсушить(1.0)
    h.досчитать()
    t4 = time.perf_counter()
    я = h._ядра
    print('ядра=%d: этап2 %.1f с · этап3 %.1f с · воркеров Σсек %.1f с · обвязка: отдать %.1f с · '
          'связать %.1f с · выдать %.1f с · отдано %d разом %d · занято работников на ответах: %s'
          % (ядра, t3 - t2, t4 - t3, acc['сек'], acc['отдать'], acc['связать'], acc['выдать'],
             getattr(я, 'мазков', 0), getattr(я, 'разом', 0),
             dict(sorted(acc['занятость'].items()))), flush=True)


if __name__ == '__main__':
    P.включить_нативные()
    for c in ([int(x) for x in sys.argv[1:]] or [1, 4]):
        прогон(c)
