# -*- coding: utf-8 -*-
"""Снимок НАСТОЯЩИХ вызовов `укладка._сплошь`: входы + ответы (все поля весов).

    python dump_spolsh.py --side 700 --limit 40
Пишет `out/spolsh_dump.npz`.
"""

import argparse
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(ЗДЕСЬ)), 'движок'))

import paint_copy2 as pc                                      # noqa: E402
from кисть import укладка                                     # noqa: E402

Записи = []
Лим = 40
Стат = 0


def обёртка(родная):
    def сплошь(xs, ys, веса, X, Y, D, ii, jj):
        global Стат
        Стат += 1
        надо = len(Записи) < Лим
        с = None
        if надо:
            с = (np.array(xs, np.float64, copy=True), np.array(ys, np.float64, copy=True),
                 [np.array(w, np.float64, copy=True) for w in веса],
                 np.array(X, np.float64, copy=True), np.array(Y, np.float64, copy=True),
                 np.array(D, np.float64, copy=True), np.array(ii, np.int64, copy=True),
                 np.array(jj, np.int64, copy=True))
        ответ = родная(xs, ys, веса, X, Y, D, ii, jj)
        if с is not None:
            Записи.append((с, (np.array(ответ[0], np.float64, copy=True),
                               np.array(ответ[1], np.float64, copy=True),
                               [np.array(w, np.float64, copy=True) for w in ответ[2]])))
        return ответ
    return сплошь


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=r'E:\Neural\photocraft\work\733\733_matte_final.png')
    ap.add_argument('--side', type=int, default=700)
    ap.add_argument('--stages', default='1234')
    ap.add_argument('--seed', type=int, default=5)
    ap.add_argument('--limit', type=int, default=40)
    a = ap.parse_args()

    global Лим
    Лим = a.limit

    родная = укладка._сплошь
    укладка._сплошь = обёртка(родная)
    sys.argv = ['paint_copy2.py', '--src', a.src, '--out', os.path.join(ЗДЕСЬ, '_dump_sp'),
                '--side', str(a.side), '--seed', str(a.seed), '--stages', a.stages, '--fast']
    pc.main()
    укладка._сплошь = родная

    os.makedirs(os.path.join(ЗДЕСЬ, 'out'), exist_ok=True)
    сохран = {}
    for i, ((xs, ys, веса, X, Y, D, ii, jj), (xs2, ys2, веса2)) in enumerate(Записи):
        сохран['xs_%d' % i] = xs
        сохран['ys_%d' % i] = ys
        сохран['k_%d' % i] = np.array(len(веса))
        for c, w in enumerate(веса):
            сохран['веса_%d_%d' % (i, c)] = w
        сохран['X_%d' % i] = X
        сохран['Y_%d' % i] = Y
        сохран['D_%d' % i] = D
        сохран['ii_%d' % i] = ii
        сохран['jj_%d' % i] = jj
        сохран['xs2_%d' % i] = xs2
        сохран['ys2_%d' % i] = ys2
        for c, w in enumerate(веса2):
            сохран['веса2_%d_%d' % (i, c)] = w
    путь = os.path.join(ЗДЕСЬ, 'out', 'spolsh_dump.npz')
    np.savez_compressed(путь, **сохран)
    print('\n_сплошь: сохранено %d / всего %d → %s' % (len(Записи), Стат, путь))


if __name__ == '__main__':
    main()
