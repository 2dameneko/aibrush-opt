# -*- coding: utf-8 -*-
"""Прогрев + честный пер-колл тайминг GPU-пути `_ровнять` (клиент→агент) на реальных
размерах из трассы (562x409 и 420x420) против CPU-ядра kistbox в этом же процессе."""
import os
import sys
import time

os.environ.setdefault('KIST_GPU', '1')
ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
РАЗР = os.path.abspath(os.path.join(ЗДЕСЬ, '..', '..'))
sys.path.insert(0, РАЗР)
import numpy as np                                             # noqa: E402
import gpu                                                     # noqa: E402


def bench_gpu(h, w, n=30):
    г = np.random.default_rng(3)
    y, x = np.mgrid[0:h, 0:w]
    V = (1.1 * np.exp(-(((x - w * .5) / (w * .35)) ** 2 + ((y - h * .5) / (h * .4)) ** 2))
         + 0.05 * г.random((h, w))).astype(np.float64)
    цв = np.repeat(г.random((h, w, 3)) * 0.5 + 0.25, 1, axis=2).astype(np.float64)
    for _ in range(5):
        gpu.ровнять(V, цв, 34.0, 0.75, 0.55, None, None, None, None)
    т0 = time.perf_counter()
    for _ in range(n):
        gpu.ровнять(V, цв, 34.0, 0.75, 0.55, None, None, None, None)
    return (time.perf_counter() - т0) / n


def bench_cpu(h, w, n=30):
    sys.path.insert(0, os.path.join(РАЗР, 'windll_patch'))
    sys.path.insert(0, os.path.join(os.path.dirname(РАЗР), 'движок'))
    import native
    native.поставить()
    b = native.б
    V = np.random.default_rng(1).random((h, w)) * 1.1
    цв = np.random.default_rng(2).random((h, w, 3)) * 0.5
    v2 = np.empty_like(V)
    ушло = np.empty_like(V)
    р = native._РОВ
    аргс = lambda: (V.ctypes.data, v2.ctypes.data, цв.ctypes.data, h, w, 34.0, 0.75, 0.55,
                    None, None, None, None, ушло.ctypes.data,
                    р['ровно'], р['ровно_щель'], р['мениск'][0], р['мениск'][1],
                    р['мениск'][2], р['ровно_тон'], р['полос'], р['пол'], р['потолок'],
                    р['рассеяние'], native._СУММА_ГЛ, native.ВКС_ГЛ, native.ИКС_ГЛ)
    for _ in range(3):
        b.rovnyat_f64(*аргс())
    т0 = time.perf_counter()
    for _ in range(n):
        b.rovnyat_f64(*аргс())
    return (time.perf_counter() - т0) / n


if __name__ == '__main__':
    assert gpu.доступен()
    for h, w in ((562, 409), (420, 420), (638, 335)):
        г = bench_gpu(h, w)
        c = bench_cpu(h, w)
        print('%dx%d: GPU-кlient %.1f мс · CPU ядро %.1f мс · ×%.2f'
              % (w, h, г * 1e3, c * 1e3, c / г))
