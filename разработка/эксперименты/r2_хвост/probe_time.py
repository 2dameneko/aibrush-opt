# -*- coding: utf-8 -*-
"""Проба времени: стадии хвоста Г–М — python-стадии против Rust-ядра, на ОДНИХ кадрах.

Парное чередование (min из N) на типовых размерах кадра: ядро обязано быть быстрее
и на мелком мазке (иначе ctypes-обвязка и аллокации съедают выигрыш).

    python -X utf8 probe_time.py [повторов]
"""
import ctypes
import os
import sys
import time

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
РЗ = os.path.abspath(os.path.join(ЗДЕСЬ, '..', '..'))
sys.path.insert(0, РЗ)
sys.path.insert(0, os.path.abspath(os.path.join(РЗ, '..', 'движок')))
os.environ['PYTHONIOENCODING'] = 'utf-8'

import numpy as np                                          # noqa: E402
from кисть import укладка as У, числа as Ч                    # noqa: E402

Н = int(sys.argv[1]) if len(sys.argv) > 1 else 15
е = lambda a: a.ctypes.data                                 # noqa: E731
БОР0, БОР1 = float(Ч._БОР_РАСТЁК[0]), float(Ч._БОР_РАСТЁК[1])
ВИД = tuple(float(x) for x in Ч._ВИД)
рукоять = ctypes.CDLL(os.environ['KISTBOX_DLL_R2'])
А, Б, ЯВ = рукоять.stroke_tail_gm_a, рукоять.stroke_tail_gm_b, рукоять.stroke_tail_gm_c
А.argtypes = [ctypes.c_void_p] * 8 + [ctypes.c_size_t] * 2 + [ctypes.c_double] * 2 \
    + [ctypes.c_int] + [ctypes.c_void_p] * 4
Б.argtypes = [ctypes.c_void_p] * 2 + [ctypes.c_size_t] * 2 + [ctypes.c_double,
    ctypes.c_int, ctypes.c_double, ctypes.c_double, ctypes.c_double] \
    + [ctypes.c_size_t] * 2 + [ctypes.c_int] + [ctypes.c_void_p] * 2
ЯВ.argtypes = [ctypes.c_void_p] * 3 + [ctypes.c_size_t] * 2

rng = np.random.default_rng(11)


def кадры(bh, bw):
    f = (bh, bw)
    поля = [np.where(rng.random(f) < 0.35, rng.random(f), 0.0) ** 2 * 25.0
            for _ in range(5)]
    поля += [rng.random(f), rng.random(f) * 1.4]
    return поля, np.where(rng.random(f) < 0.4, rng.random(f), 0.0), \
        np.where(rng.random(f) < 0.3, rng.random(f) * 6.0, 0.0)


def питон(поля, Aо, hо, тау, густо):
    """то же, что делает копия строк: сборка + гильотина, рельеф/оплыть."""
    V = поля[0]
    ц = np.stack(поля[1:4], axis=-1) / np.maximum(поля[0], 1e-9)[..., None]
    кас = У.зажать(поля[4], 0.0, 1.0)
    V = np.where(У._рядом_с_плёнкой(
        1.0 - np.exp(-np.maximum(V, 0.0) / тау) >= 0.25) | (Aо > 0.02), V, 0.0)
    V_р = У._рельеф_плёнки(V, густо, None)
    V2 = У._оплыть(V, ц, hо, 1.0 - густо)
    return V, ц, кас, V_р, V2


def ядро(поля, Aо, hо, тау, густо):
    bh, bw = поля[0].shape
    Вр, В2 = np.empty((bh, bw)), np.empty((bh, bw))
    Ц = np.empty((bh, bw, 3))
    Кас, Тро = np.empty((bh, bw)), np.empty((bh, bw))
    А(*[е(поля[i]) for i in (0, 1, 2, 3, 4)], None, е(Aо), None,
       bh, bw, 1e-9, тау, 0, е(В := np.empty((bh, bw))), е(Ц), е(Кас), е(Тро))
    Б(е(В), е(hо), bh, bw, густо, 0, БОР0, БОР1, ВИД[3], int(ВИД[4]), int(ВИД[5]), 1,
      е(Вр), е(В2))
    В2 = В2 * (В.sum() / max(В2.sum(), 1e-12))
    ЯВ(е(В), е(В2), е(Ц), bh, bw)
    return В, Ц, Кас, Вр, В2


print('%-12s %10s %10s %8s' % ('кадр', 'python мин', 'ядро мин', 'x'), flush=True)
for (bh, bw) in [(48, 48), (96, 96), (200, 200), (420, 380), (900, 800)]:
    поля, Aо, hо = кадры(bh, bw)
    тау, густо = 0.5, 0.3
    п, я = [], []
    for _ in range(Н):
        t = time.perf_counter(); питон(поля, Aо, hо, тау, густо); п.append(
            time.perf_counter() - t)
        t = time.perf_counter(); ядро(поля, Aо, hо, тау, густо); я.append(
            time.perf_counter() - t)
    a, b = min(п), min(я)
    print('%-12s %10.5f %10.5f %8.2f' % ('%d×%d' % (bh, bw), a, b, a / b), flush=True)
