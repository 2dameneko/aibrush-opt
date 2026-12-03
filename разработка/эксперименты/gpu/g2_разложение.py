# -*- coding: utf-8 -*-
"""G2: разложение round-trip: запись в буфер / дверной звонок (агент считает) / чтение ответа."""
import os
import sys
import time

os.environ['KIST_GPU'] = '1'
os.environ['KIST_GPU_MIN_PX'] = '1'
ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
РАЗР = os.path.abspath(os.path.join(ЗДЕСЬ, '..', '..'))
sys.path.insert(0, РАЗР)
import numpy as np                            # noqa: E402
import gpu                                    # noqa: E402

assert gpu.доступен()

журнал = dict(запись=0.0, звонок=0.0, н=0)
_w0, _r0 = gpu._writeline, gpu._readline


def w(s, д):
    т = time.perf_counter()
    _w0(s, д)
    журнал['запись'] += time.perf_counter() - т


def r(s):
    т = time.perf_counter()
    о = _r0(s)
    журнал['звонок'] += time.perf_counter() - т
    журнал['н'] += 1
    return о


gpu._writeline, gpu._readline = w, r

г = np.random.default_rng(1)
for h, w_ in ((64, 64), (224, 224)):
    V = (г.random((h, w_)) * 0.8 + 0.2).astype(np.float64)
    цв = (г.random((h, w_, 3)) * 0.5 + 0.25).astype(np.float64)
    for _ in range(10):
        gpu.ровнять(V, цв, 34.0, 0.75, 0.55, None, None, None, None)
    журнал['запись'] = журнал['звонок'] = 0.0
    журнал['н'] = 0
    т0 = time.perf_counter()
    for _ in range(100):
        gpu.ровнять(V, цв, 34.0, 0.75, 0.55, None, None, None, None)
    полн = (time.perf_counter() - т0) / 100 * 1e3
    з = (журнал['запись']) / 100 * 1e3
    зк = (журнал['звонок']) / 100 * 1e3
    print('%dx%d: всего %.2f мс · JSON-запись %.2f · звонок(агент+сеть) %.2f · остальное(копии/readback) %.2f'
          % (w_, h, полн, з, зк, полн - з - зк), flush=True)
