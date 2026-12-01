# -*- coding: utf-8 -*-
"""Снимок НАСТОЯЩИХ вызовов `_шум` (импортирован по имени во многие модули) на живом прогоне.

    python dump_noise.py --side 300 --limit 600

Пишет `out/noise_dump.npz`.
"""

import argparse
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)
sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))

import paint_copy2 as pc                                      # noqa: E402
from кисть import пряди, борозда, зерно, мягкая, набор, снятие, срастание, укладка  # noqa: E402

Записи = []
Лим = 600
Стат = 0
МОДУЛИ = [борозда, зерно, мягкая, набор, снятие, срастание, укладка]


def состояние(б):
    с = б.bit_generator.state['state']
    ст, инк = int(с['state']), int(с['inc'])
    М = (1 << 64) - 1
    return np.array([(ст >> 64) & М, ст & М, (инк >> 64) & М, инк & М,
                     int(б.bit_generator.state.get('has_uint32', 0)),
                     int(б.bit_generator.state.get('uinteger', 0))], np.uint64)


def обёртка(родная):
    def шум(rng, n, m, масштаб):
        global Стат
        Стат += 1
        с = состояние(rng) if len(Записи) < Лим else None
        ответ = родная(rng, n, m, масштаб)
        if с is not None:
            Записи.append((с, int(n), int(m), float(масштаб), np.array(ответ, np.float64)))
        return ответ
    return шум


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=r'E:\Neural\photocraft\work\733\733_matte_final.png')
    ap.add_argument('--side', type=int, default=300)
    ap.add_argument('--stages', default='1234')
    ap.add_argument('--seed', type=int, default=5)
    ap.add_argument('--limit', type=int, default=600)
    a = ap.parse_args()

    global Лим
    Лим = a.limit

    родная = пряди._шум
    новая = обёртка(родная)
    пряди._шум = новая
    for мод in МОДУЛИ:
        if getattr(мод, '_шум', None) is родная:
            setattr(мод, '_шум', новая)

    sys.argv = ['paint_copy2.py', '--src', a.src, '--out', os.path.join(ЗДЕСЬ, '_dump_noise'),
                '--side', str(a.side), '--seed', str(a.seed), '--stages', a.stages, '--fast']
    pc.main()

    пряди._шум = родная
    for мод in МОДУЛИ:
        setattr(мод, '_шум', родная)

    os.makedirs(os.path.join(ЗДЕСЬ, 'out'), exist_ok=True)
    сохран = {}
    for i, (с, n, m, мас, отв) in enumerate(Записи):
        сохран['с_%d' % i] = с
        сохран['n_%d' % i] = np.array(n)
        сохран['m_%d' % i] = np.array(m)
        сохран['мас_%d' % i] = np.array(мас)
        сохран['о_%d' % i] = отв
    путь = os.path.join(ЗДЕСЬ, 'out', 'noise_dump.npz')
    np.savez_compressed(путь, **сохран)
    print('\nшум: сохранено %d / всего %d → %s' % (len(Записи), Стат, путь))


if __name__ == '__main__':
    main()
