# -*- coding: utf-8 -*-
"""точки_этапы.py — откуда крапины: контроль исходника и бисекция по этапам.

Считает «точки» (мелкие тёмные изолированные блобы) на площади листа:
  * в САМОМ исходнике (контроль: если там шум, живопись его честно копирует);
  * в b040_p40 при этапах 1234 / 123 / 12 (какой этап их ставит).
Всё на 1400 px — быстрый и сравнимый масштаб (кисть задана абсолютными px).
"""
import os
import subprocess
import time

import numpy as np
from PIL import Image
from scipy import ndimage as nd

ЗДЕСЬ = r'E:\Neural\aibrush-opt\разработка'
PY = r'C:\Users\lekhin\AppData\Local\Temp\opencode\aibrush-venv\Scripts\python.exe'
SRC = os.path.join(ЗДЕСЬ, 'out', '_пресеты_732_h2880', 'source_h2880.png')
DARK, MAX_PX, МЕДИАНА = 22, 40, 9


def точки_счёт(пнг, доля=1.0):
    a = np.asarray(Image.open(пнг).convert('RGB'), dtype=np.float32)
    h, w = a.shape[:2]
    if доля < 1.0:
        a = a[:int(h * доля), :int(w * доля)]
    L = a.mean(2)
    база = nd.median_filter(L, size=МЕДИАНА, mode='nearest')
    маска = L < база - DARK
    метки, n = nd.label(маска)
    площ = np.bincount(метки.ravel())
    мелкие = (площ >= 1) & (площ <= MAX_PX)
    мелкие[0] = False
    n_точек = int((площ[мелкие] > 0).sum())
    Mpx = L.size / 1e6
    return n_точек, n_точек / Mpx


def прогон(этапы, out):
    env = dict(os.environ, PYTHONPATH=r'..\движок;windll_patch', PYTHONIOENCODING='utf-8')
    for к in ('KIST_SPLAT_RUN', 'KIST_NATIVE', 'KIST_GPU', 'KIST_ПРИБЛ', 'KIST_BATCH'):
        env.pop(к, None)
    cmd = [PY, '-X', 'utf8', 'paint_bands.py', '--src', SRC, '--side', '1400',
           '--seed', '5', '--stages', этапы, '--fast', '--полосы', '14', '--ось', 'x',
           '--гало', '48', '--кисть', '0.4', '--плотность', '4.0', '--out', out]
    т0 = time.perf_counter()
    subprocess.run(cmd, cwd=ЗДЕСЬ, env=env, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return time.perf_counter() - т0, os.path.join(ЗДЕСЬ, out, 'copy.png')


if __name__ == '__main__':
    # контроль: сам исходник, приведённый к 1400
    им = Image.open(SRC).convert('RGB')
    к = 1400.0 / им.width
    им = им.resize((1400, max(1, int(round(им.height * к)))), Image.LANCZOS)
    п = os.path.join(ЗДЕСЬ, 'out', '_точки_этапы')
    os.makedirs(п, exist_ok=True)
    src1400 = os.path.join(п, 'исходник_1400.png')
    им.save(src1400)
    n, пл = точки_счёт(src1400)
    print('ИСХОДНИК (control): %d точек · %.0f на Мпкс' % (n, пл))

    for этапы in ('1234', '123', '12'):
        wall, лист = прогон(этапы, 'out/_точки_этапы/s%s' % этапы)
        n, пл = точки_счёт(лист)
        print('этапы %-4s: %d точек · %.0f на Мпкс · %.0f с' % (этапы, n, пл, wall), flush=True)