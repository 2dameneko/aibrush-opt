# -*- coding: utf-8 -*-
"""Снимок НАСТОЯЩИХ вызовов `борозды` (импортирована по имени в укладку) на живом прогоне.

    python dump_borozdy.py --side 700 --limit 40
Пишет `out/borozdy_dump.pkl`.
"""

import argparse
import os
import pickle
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(ЗДЕСЬ)), 'движок'))

import paint_copy2 as pc                                      # noqa: E402
from кисть import борозда as Б, укладка as У                 # noqa: E402

Записи = []
Лим = 40
Стат = 0


def состояние(б):
    с = б.state['state']
    ст, инк = int(с['state']), int(с['inc'])
    М = (1 << 64) - 1
    return np.array([(ст >> 64) & М, ст & М, (инк >> 64) & М, инк & М,
                     int(б.state.get('has_uint32', 0)), int(б.state.get('uinteger', 0))],
                    np.uint64)


def обёртка(родная):
    def борозды(с, к, путь, p, кас, густо, rng, X, Y, перепад):
        global Стат
        Стат += 1
        надо = len(Записи) < Лим
        с_ = None
        if надо:
            с_ = (с, к, путь, np.array(p, np.float64, copy=True),
                  np.array(кас, np.float64, copy=True), float(густо),
                  состояние(rng.bit_generator), np.array(X, np.float64, copy=True),
                  np.array(Y, np.float64, copy=True),
                  None if перепад is None else np.array(перепад, np.float64, copy=True))
        ответ = родная(с, к, путь, p, кас, густо, rng, X, Y, перепад)
        if с_ is not None:
            Записи.append((с_, ответ, состояние(rng.bit_generator)))
        return ответ
    return борозды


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

    родная = Б.борозды
    новая = обёртка(родная)
    Б.борозды = новая
    У.борозды = новая                 # укладка ввезла её по имени — подменяем там же

    sys.argv = ['paint_copy2.py', '--src', a.src, '--out', os.path.join(ЗДЕСЬ, '_dump_бор'),
                '--side', str(a.side), '--seed', str(a.seed), '--stages', a.stages, '--fast']
    pc.main()

    Б.борозды = родная
    У.борозды = родная

    os.makedirs(os.path.join(ЗДЕСЬ, 'out'), exist_ok=True)
    путь = os.path.join(ЗДЕСЬ, 'out', 'borozdy_dump.pkl')
    with open(путь, 'wb') as ф:
        pickle.dump(Записи, ф, protocol=4)
    print('\nборозды: сохранено %d / всего %d → %s' % (len(Записи), Стат, путь))
if __name__ == '__main__':
    main()
