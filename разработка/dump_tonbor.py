# -*- coding: utf-8 -*-
"""Снимок НАСТОЯЩИХ вызовов `тон_борозды` (импортирована в укладку) на живом прогоне.

    python dump_tonbor.py --side 700 --limit 40
Пишет `out/tonbor_dump.pkl`.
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


def обёртка(родная):
    def тон_борозды(с, бор, профиль, масса, видно, недомес, ds):
        global Стат
        Стат += 1
        надо = len(Записи) < Лим
        с_ = None
        if надо and бор is not None and getattr(с, 'вед', None) is not None:
            с_ = (np.array(бор[0], np.float64, copy=True),
                  np.array(профиль, np.float64, copy=True),
                  np.array(масса, np.float64, copy=True),
                  np.array(видно, np.float64, copy=True),
                  np.array(с.вед, np.int64, copy=True),
                  float(недомес), float(ds))
        ответ = родная(с, бор, профиль, масса, видно, недомес, ds)
        if с_ is not None:
            Записи.append((с_, None if ответ is None else np.array(ответ, np.float64, copy=True)))
        return ответ
    return тон_борозды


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

    родная = Б.тон_борозды
    новая = обёртка(родная)
    Б.тон_борозды = новая
    У.тон_борозды = новая

    sys.argv = ['paint_copy2.py', '--src', a.src, '--out', os.path.join(ЗДЕСЬ, '_dump_tb'),
                '--side', str(a.side), '--seed', str(a.seed), '--stages', a.stages, '--fast']
    pc.main()

    Б.тон_борозды = родная
    У.тон_борозды = родная

    os.makedirs(os.path.join(ЗДЕСЬ, 'out'), exist_ok=True)
    путь = os.path.join(ЗДЕСЬ, 'out', 'tonbor_dump.pkl')
    with open(путь, 'wb') as ф:
        pickle.dump(Записи, ф, protocol=4)
    print('\nтон_борозды: сохранено %d / всего %d → %s' % (len(Записи), Стат, путь))


if __name__ == '__main__':
    main()
