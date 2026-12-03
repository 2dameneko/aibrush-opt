# -*- coding: utf-8 -*-
"""Какие мазки стоят под крапинами: этап, цвет, ширина последнего накрывшего мазка."""
import glob
import json
import os

import numpy as np
from PIL import Image
from scipy import ndimage as nd

ЛИСТ = r'out\_пресеты_732_h2880\b040_p40\copy.png'
ЖУРНАЛЫ = sorted(glob.glob(r'out\_пресеты_732_h2880\b040_p40\полоса_*.jsonl'))
ГАЛО, ПОЛОС = 48, 14
БОКС = (2500, 700, 3700, 1900)          # лицо
СИД = 5


def центры_точек():
    a = np.asarray(Image.open(ЛИСТ).convert('RGB').crop(БОКС), dtype=np.float32)
    L = a.mean(2)
    база = nd.median_filter(L, size=9, mode='nearest')
    м = L < база - 22
    метки, n = nd.label(м)
    площ = np.bincount(метки.ravel())
    ок = (площ >= 1) & (площ <= 40)
    ок[0] = False
    ц = nd.center_of_mass(м, метки, np.where(ок)[0])
    return [(БОКС[0] + y, БОКС[1] + x) for y, x in ц]   # (x, y) листа


def индекс_полосы():
    """для каждой полосы — (x0, ширина, список мазков с bbox)."""
    рез = []
    step = -(-2800 // ПОЛОС) if False else -(-3843 // ПОЛОС)
    for k, п in enumerate(ЖУРНАЛЫ):
        начало = k * step
        x0 = max(0, начало - ГАЛО)
        мазки = []
        for стр in open(п, encoding='utf-8'):
            if 'ctrl' not in стр:
                continue
            d = json.loads(стр)
            c = d['ctrl']
            xs = [p[0] for p in c]
            ys = [p[1] for p in c]
            sz = float(d.get('size') or 0)
            мазки.append((min(xs) - sz / 2, min(ys) - sz / 2, max(xs) + sz / 2, max(ys) + sz / 2,
                          d.get('layer'), sz, sum(d.get('color') or [0, 0, 0]) / 3.0,
                          float(d.get('pressure') or 0)))
        рез.append((x0, мазки))
    return рез


if __name__ == '__main__':
    точки = центры_точек()
    print('точек для разбора:', len(точки))
    полосы = индекс_полосы()
    итог = {}
    цвета = {}
    непокрыто = 0
    for x, y in точки:
        k = min(ПОЛОС - 1, max(0, int(x // 275)))
        x0, мазки = полосы[k]
        cx = x - x0
        нашли = None
        for м in мазки:
            if м[0] <= cx <= м[2] and м[1] <= y <= м[3]:
                нашли = м
        if нашли is None:
            непокрыто += 1
            continue
        слой = нашли[4]
        итог[слой] = итог.get(слой, 0) + 1
        цвета.setdefault(слой, []).append((нашли[6], нашли[5], нашли[7]))
    print('не покрыто ни одним мазком:', непокрыто)
    for слой, n in sorted(итог.items(), key=lambda p: -p[1]):
        a = np.array(цвета[слой])
        print('  %-10s %4d точек · цвет мазка %.0f · ширина %.1f px · нажим %.2f' % (
            слой, n, np.median(a[:, 0]), np.median(a[:, 1]), np.median(a[:, 2])))