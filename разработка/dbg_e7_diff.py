# -*- coding: utf-8 -*-
"""Отладка Е-7: чем spawn-лист отличается от последовательного — поле за полем, до первого расхождения."""
import os
import sys

import numpy as np

import кисть as К
from кисть import Холст, Кисть, путь_с_нажимом
import кисть.ядра as Я

Я.С_МАЗКА = int(os.environ.get('KIST_SPAWN_FIRST', '48')) if os.environ.get('KIST_SPAWN') else 0

ПРЕСЕТЫ = os.path.join(os.path.dirname(os.path.abspath(К.__file__)), '..', 'пресеты')
Ш, В = 480, 360
КРАСКИ = [(180, 60, 60), (60, 90, 150), (230, 210, 170), (90, 120, 80)]


def лист(ядро, сид=5):
    х = Холст(Ш, В, грунт=(214, 206, 193), px_на_мм=8.0, ядра=ядро)
    кисти = [Кисть.из_файла(os.path.join(ПРЕСЕТЫ, имя + '.json'), ширина=ш)
             for имя, ш in (('круглая', 34), ('плоская', 46), ('сухая', 30), ('круглая', 22))]
    n = 0
    for сдв in range(2):
        for номер, к in enumerate(кисти):
            for i in range(13):
                y = 40 + ((i * 137 + номер * 211 + сдв * 53) % (В - 80))
                x = 40 + ((i * 89 + номер * 149 + сдв * 97) % (Ш - 120))
                т = путь_с_нажимом([(x, y), (x + 70 + 4 * номер, y + 25 - 9 * (номер % 3))], к.ширина,
                                   нажим=0.35 + 0.2 * (i % 3), сид=сид * 1000 + n)
                х.мазок(т, КРАСКИ[n % 4], к, сид=сид * 1000 + n, нагрузка=0.25 + 0.2 * (i % 4), слой='основа')
                n += 1
    return х


def снять(х, путь):
    х.досчитать()
    д = {}
    for имя, с in х._слои.items():
        for поле in ('_цвет', '_покрытие', '_толщина', '_влажность'):
            a = getattr(с, поле, None)
            if a is not None:
                д['%s/%s' % (имя, поле)] = np.asarray(a, np.float32)
    np.savez(pуть, **д) if False else np.savez(путь, **д)


if __name__ == '__main__':
    снять(лист(1), r'out\_spawn\dbg_serial.npz')
    снять(лист(int(sys.argv[1]) if len(sys.argv) > 1 else 2), r'out\_spawn\dbg_spawn.npz')
    a = np.load(r'out\_spawn\dbg_serial.npz')
    b = np.load(r'out\_spawn\dbg_spawn.npz')
    for к in a.files:
        x, y = a[к], b[к]
        ne = x != y
        ne2 = ne.any(-1) if ne.ndim == 3 else ne
        if not ne2.any():
            print('%-24s равны' % к)
            continue
        ys, xs = np.nonzero(ne2)
        print('%-24s differing px: %d · рамка (%d,%d)-(%d,%d) · max|d|=%.6g'
              % (к, ne2.sum(), xs.min(), ys.min(), xs.max(), ys.max(),
                 np.abs(x.astype(np.float64) - y.astype(np.float64)).max()))
        print('%-24s differing px: %d · рамка (%d,%d)-(%d,%d) · первый %s != %s · max|d|=%.6g'
              % (к, ne.sum(), xs.min(), ys.min(), xs.max(), ys.max(), x[ys[0], xs[0]], y[ys[0], xs[0]],
                 np.abs(x.astype(np.float64) - y.astype(np.float64)).max()))
