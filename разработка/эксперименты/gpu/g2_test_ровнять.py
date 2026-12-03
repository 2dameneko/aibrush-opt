# -*- coding: utf-8 -*-
"""G2/STOP-2: корректность GPU `ровнять` vs движковый numpy-эталон (f64).

Запуск (из разработки): set KIST_GPU=1
  aibrush-venv\\python.exe -X utf8 out\\_g2_gpu\\g2_test_ровнять.py

Кейсы: своя плёнка с дырами; шов с лежащей (рядом/след/трогает/ц_рядом); голый холст.
Метрика: max/средн |Δ| по V2/ушло/цвет и масштаб относительно max поля.
"""
import os
import sys
import time

os.environ.setdefault('KIST_GPU', '1')
ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
РАЗР = os.path.abspath(os.path.join(ЗДЕСЬ, '..', '..'))
sys.path.insert(0, os.path.join( os.path.dirname(РАЗР), 'движок'))

import numpy as np                                            # noqa: E402
from кисть.укладка import _ровнять                            # noqa: E402
sys.path.insert(0, РАЗР)
import gpu                                                    # noqa: E402


def кейс(name, h=380, w=460, щель=False, семя=7):
    г = np.random.default_rng(семя)
    тау, W, доля = 0.55, 34.0, 0.75
    y, x = np.mgrid[0:h, 0:w]
    V = 1.2 * np.exp(-(((x - w * 0.45) / (w * 0.30)) ** 2 +
                       ((y - h * 0.5) / (h * 0.35)) ** 2))
    V = V + 0.02 * г.random((h, w))
    # дыра в плёнке
    V[120:160, 200:260] = 0.05
    цвет = np.zeros((h, w, 3), np.float64)
    цвет[..., 0] = 0.30 + 0.1 * V
    цвет[..., 1] = 0.18
    цвет[..., 2] = 0.42 - 0.1 * V
    рядом = ц_рядом = трогает = след = None
    if щель:
        рядом = 0.9 * np.exp(-(((x - w * 0.78) / (w * 0.10)) ** 2 +
                               ((y - h * 0.5) / (h * 0.55)) ** 2))
        ц_рядом = np.zeros((h, w, 3), np.float64)
        ц_рядом[..., 0] = 0.6
        ц_рядом[..., 1] = 0.25
        ц_рядом[..., 2] = 0.1
        трогает = (V > 0.2 * тау) * 1.0
        след = (рядом > 0.2 * тау) * 1.0
    V1, ц1 = V.copy(), цвет.copy()
    V2д, у1 = _ровнять(V1, ц1, W, доля, тау, рядом=рядом, ц_рядом=ц_рядом,
                       трогает=трогает, след=след)
    V2г, уг, ц2 = gpu.ровнять(V, цвет.copy(), W, доля, тау, рядом, ц_рядом, трогает, след)
    дв = dict(
        V2=np.max(np.abs(V2д - V2г)),
        V2ср=np.mean(np.abs(V2д - V2г)),
        цвет=np.max(np.abs(ц1 - ц2)),
        масштаб=float(max(V.max(), 1e-9)),
    )
    if (у1 is None) != (уг is None):
        дв['ушло'] = 'НЕСОВПАДЕНИЕ None'
    elif у1 is not None:
        дв['ушло'] = float(np.max(np.abs(у1 - уг)))
    return дв


def main():
    assert gpu.доступен(), 'агент не поднят (KIST_GPU=1, запустите g2_gpu_agent.py)'
    т0 = time.perf_counter()
    print('простой:', кейс('плёнка+дыра'))
    print('шов    :', кейс('шов', щель=True, семя=11))
    тс = time.perf_counter() - т0
    # пер-колл тайминг GPU-пути на типичном окне
    h = w = 420
    г = np.random.default_rng(3)
    V = np.abs(г.random((h, w))) * 1.1
    цв = np.repeat(г.random((h, w, 3)), 1, axis=2)
    т0 = time.perf_counter()
    for _ in range(10):
        gpu.ровнять(V, цв, 34.0, 0.75, 0.55, None, None, None, None)
    print('10 вызовов GPU (420x420): %.1f мс/зов' % (1e3 * (time.perf_counter() - т0) / 10))
    print('тест %.1f с' % тс)


if __name__ == '__main__':
    main()
