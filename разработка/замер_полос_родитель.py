# Замер родительских фаз paint_bands (outside детей) + стоимость передачи подготовки.
#
# Фазы: load_source(лист) · сборка заданий (кропы+pickle) · сшить (2 поля) · запись PNG (2×).
# Плюс: стоимость «подготовки на весь лист» — blur_rgb×4, flow×4, маски этапа 4: время,
# MB в памяти, MB/time pickle (protocol 5) одним куском и по-полосно (то, что потянет
# каждый spawn-ребёнок). Синтетика для сшивки — нули нужной формы, коды те же.
import os
import pickle
import sys
import time
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding='utf-8')
import numpy as np

SRC = r'E:\Neural\photocraft\work\733\733_matte_final.png'
СТОРОНЫ = [int(x) for x in (sys.argv[1].split(',') if len(sys.argv) > 1 else ['1400'])]

import paint_copy2 as pc
import paint_bands as pb

for side in СТОРОНЫ:
    print(f'\n================ лист {side} ================')
    т0 = time.perf_counter()
    src = pc.load_source(SRC, side)
    t_load = time.perf_counter() - т0
    H, W = src.shape[:2]
    print(f'load_source: {t_load:.2f} с · лист {W}×{H}')

    for N, гало in ((4, 160), (8, 160)):
        рубежи = pb.границы(N, H)
        т0 = time.perf_counter()
        задания = []
        for i, (нач, кон) in enumerate(рубежи):
            окно = (slice(max(0, нач - гало), min(H, кон + гало)), slice(None))
            задания.append((np.ascontiguousarray(src[окно]), 5 + i, '1234', (214, 206, 193), '', i, 1.4, 0.85, True))
        t_jobs = time.perf_counter() - т0
        т0 = time.perf_counter()
        байт = sum(len(pickle.dumps(z, protocol=5)) for z in задания)
        t_pk = time.perf_counter() - т0
        print(f'полос {N}: задания (кропы) собрать {t_jobs:.2f} с, pickle → {байт / 2**20:.0f} МБ за {t_pk:.2f} с; '
              f'ответ ребёнка 2×uint16 кропа = {2 * задания[1][0].nbytes // 2:.0f} МБ/полосу '
              f'(pickle-приём родителем: {2 * N * задания[1][0].nbytes // 2 / 2**20:.0f} МБ всего)')

    # сшивка и PNG — синтетика нужной формы (нули), те же пути кода
    N, гало = 4, 160
    рубежи = pb.границы(N, H)
    результаты = []
    for i, (нач, кон) in enumerate(рубежи):
        h = min(H, кон + гало) - max(0, нач - гало)
        arr = np.zeros((h, W, 3), np.uint16)
        результаты.append((i, arr, arr.copy(), 0.0))
    т0 = time.perf_counter()
    for поле in (1, 2):
        лист = pb.сшить(результаты, рубежи, (H, W), поле, 'y', гало, гало)
    t_sch = time.perf_counter() - т0
    os.makedirs('out\\_замер_фазы', exist_ok=True)
    т0 = time.perf_counter()
    for имя in ('copy.png', 'copy_flat.png'):
        pb.написать(os.path.join('out\\_замер_фазы', '_syn_' + имя), лист)
    t_png = time.perf_counter() - т0
    print(f'сшить×2: {t_sch:.2f} с · написать PNG×2: {t_png:.2f} с')

    # -------- подготовка на весь лист (hoist-кандидаты)
    print('подготовка на весь лист (то, что сейчас каждая полоса делает сама):')
    Ф = defaultdict(float)
    т0 = time.perf_counter(); col1 = pc.blur_rgb(src, 30); Ф['blur30'] = time.perf_counter() - т0
    т0 = time.perf_counter(); col2 = pc.blur_rgb(src, 7.0); Ф['blur7'] = time.perf_counter() - т0
    т0 = time.perf_counter(); col3 = pc.blur_rgb(src, 2.0); Ф['blur2'] = time.perf_counter() - т0
    т0 = time.perf_counter(); col4 = pc.blur_rgb(src, 1.0); Ф['blur1'] = time.perf_counter() - т0
    т0 = time.perf_counter(); f1 = pc.flow(src, 18.0); Ф['flow18'] = time.perf_counter() - т0
    т0 = time.perf_counter(); f2 = pc.flow(src, 6.0); Ф['flow6'] = time.perf_counter() - т0
    т0 = time.perf_counter(); f3 = pc.flow(src, 2.0); Ф['flow2'] = time.perf_counter() - т0
    т0 = time.perf_counter(); f4 = pc.flow(src, 1.5); Ф['flow1.5'] = time.perf_counter() - т0
    from scipy import ndimage as nd
    т0 = time.perf_counter()
    L = src.mean(2)
    dark = nd.binary_dilation((L - nd.uniform_filter(L, 25)) < -0.05, iterations=2)
    light = nd.binary_dilation((L - nd.uniform_filter(L, 41)) > 0.07, iterations=2)
    edge = nd.binary_dilation((f4[2] > 0.30) & (f4[1] > 0.25), iterations=1)
    Ф['маски8'] = time.perf_counter() - т0
    подготовка = {'blur': [col1, col2, col3, col4], 'flow': [f1, f2, f3, f4],
                  'маски': (dark, light, edge)}
    MB = sum(a.nbytes for b in подготовка['blur'] for a in [b]) / 2**20
    MF = sum(a.nbytes for s in подготовка['flow'] for a in s) / 2**20
    MM = sum(a.nbytes for a in подготовка['маски']) / 2**20
    т0 = time.perf_counter()
    байт = len(pickle.dumps(подготовка, protocol=5))
    t_pk = time.perf_counter() - т0
    for к, v in Ф.items():
        print(f'  {к:<8} {v:5.2f} с')
    print(f'  ИТОГО {sum(Ф.values()):.1f} с · память blur {MB:.0f} + flow {MF:.0f} + маски {MM:.0f} МБ · '
          f'pickle одним куском {байт / 2**20:.0f} МБ за {t_pk:.1f} с')
    # сколько потянул бы каждый ребёнок, если слать только свой кроп подготовки
    N = 4
    рубежи = pb.границы(N, H)
    нач, кон = рубежи[1]
    окр = (slice(max(0, нач - 160), min(H, кон + 160)), slice(None))
    фраг = {'blur': [b[окр] for b in подготовка['blur']],
            'flow': [tuple(a[окр] for a in s) for s in подготовка['flow']],
            'маски': tuple(a[окр] for a in подготовка['маски'])}
    т0 = time.perf_counter()
    байт2 = len(pickle.dumps(фраг, protocol=5))
    t_pk2 = time.perf_counter() - т0
    print(f'  кроп подготовки на полосу (1/4): {байт2 / 2**20:.0f} МБ pickle за {t_pk2:.2f} с на ребёнка')
    del src
