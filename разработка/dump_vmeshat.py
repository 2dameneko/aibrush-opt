# -*- coding: utf-8 -*-
"""Снимок НАСТОЯЩИХ вызовов `укладка._вмешать` (входы + ответы) на живом прогоне.

    python dump_vmeshat.py --side 300 --limit 300
Пишет `out/vmeshat_dump.npz`.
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
Лим = 300
Стат = 0


def обёртка(родная):
    def вмешать(V, вмешано, ц_нов, Cо, eps):
        global Стат
        Стат += 1
        надо = len(Записи) < Лим
        с = None
        if надо:
            с = (np.array(V, np.float64, copy=True),
                 None if вмешано is None else np.array(вмешано, np.float64, copy=True),
                 np.array(ц_нов, np.float64, copy=True),
                 np.array(Cо, np.float64, copy=True),
                 float(eps))
        ответ = родная(V, вмешано, ц_нов, Cо, eps)
        if с is not None:
            Записи.append((с, (np.array(ответ[0], np.float64), np.array(ответ[1], np.float64))))
        return ответ
    return вмешать


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=r'E:\Neural\photocraft\work\733\733_matte_final.png')
    ap.add_argument('--side', type=int, default=300)
    ap.add_argument('--stages', default='1234')
    ap.add_argument('--seed', type=int, default=5)
    ap.add_argument('--limit', type=int, default=300)
    a = ap.parse_args()

    global Лим
    Лим = a.limit

    родная = укладка._вмешать
    укладка._вмешать = обёртка(родная)
    sys.argv = ['paint_copy2.py', '--src', a.src, '--out', os.path.join(ЗДЕСЬ, '_dump_vm'),
                '--side', str(a.side), '--seed', str(a.seed), '--stages', a.stages, '--fast']
    pc.main()
    укладка._вмешать = родная

    os.makedirs(os.path.join(ЗДЕСЬ, 'out'), exist_ok=True)
    сохран = {}
    for i, ((V, вм, цн, cо, eps), (m, цв)) in enumerate(Записи):
        сохран['V_%d' % i] = V
        if вм is not None:
            сохран['вм_%d' % i] = вм
        сохран['цн_%d' % i] = цн
        сохран['cо_%d' % i] = cо
        сохран['eps_%d' % i] = np.array(eps)
        сохран['m_%d' % i] = m
        сохран['цв_%d' % i] = цв
    путь = os.path.join(ЗДЕСЬ, 'out', 'vmeshat_dump.npz')
    np.savez_compressed(путь, **сохран)
    print('\n_вмешать: сохранено %d / всего %d → %s' % (len(Записи), Стат, путь))


if __name__ == '__main__':
    main()
