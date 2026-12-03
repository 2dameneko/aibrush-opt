# -*- coding: utf-8 -*-
"""G2: из чего состоит пол ~9.3 мс GPU-пути: транспорт (ping) против тела `_ровнять` на агенте."""
import os
import sys
import time

os.environ['KIST_GPU'] = '1'
os.environ['KIST_GPU_MIN_PX'] = '1'          # не резать мелкие окна — замеряем пол
ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
РАЗР = os.path.abspath(os.path.join(ЗДЕСЬ, '..', '..'))
sys.path.insert(0, РАЗР)
import numpy as np                            # noqa: E402
import gpu                                    # noqa: E402

assert gpu.доступен()

# транспорт: TCP JSON ping туда-обратно, если агент его знает; иначе — ровнять 8x8
г = np.random.default_rng(1)


def тлов(h, w, n=100):
    V = (г.random((h, w)) * 0.8 + 0.2).astype(np.float64)
    цв = (г.random((h, w, 3)) * 0.5 + 0.25).astype(np.float64)
    for _ in range(5):
        gpu.ровнять(V, цв, 34.0, 0.75, 0.55, None, None, None, None)
    т0 = time.perf_counter()
    for _ in range(n):
        gpu.ровнять(V, цв, 34.0, 0.75, 0.55, None, None, None, None)
    return (time.perf_counter() - т0) / n * 1e3


стр = []
for h, w in ((8, 8), (64, 64), (128, 128), (224, 224), (400, 400)):
    стр.append('%4dx%4d (%7d px): %6.2f мс' % (w, h, h * w, тлов(h, w)))
    print(стр[-1], flush=True)
open(os.path.join(ЗДЕСЬ, 'g2_пол.txt'), 'w', encoding='utf-8').write('\n'.join(стр) + '\n')
