# -*- coding: utf-8 -*-
"""Снимок НАСТОЯЩИХ вызовов масок движка (`_рамка`, `_круг`, `_мениск`, `_дыры`, `_разлить`, `_шов`,
`_сравнять_шов`) на живом прогоне: входы, аргументы, выходы, — чтобы сверять Rust побитово.

    python dump_masks.py --side 400 --limit 400

Пишет `out/mask_dump.npz`.
"""
import argparse
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)
sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))

from кисть import укладка as У                              # noqa: E402
import paint_copy2 as pc                                     # noqa: E402

Записи = {'рамка': [], 'круг': [], 'мениск': [], 'дыры': [], 'разлить': [], 'шов': [],
          'сравнять_шов': []}
Стат = {к: 0 for к in Записи}
Лимит = 300


def сохранить(ключ, данные):
    if Стат[ключ] < Лимит:
        Записи[ключ].append(данные)
    Стат[ключ] += 1


def обёртка_рамка(родная):
    def рамка(a, поле=0):
        срезы = родная(a, поле)
        сохранить('рамка', (np.array(a, np.uint8, copy=True), np.array(поле),
                            np.array(0 if срезы is None else 1),
                            np.array(срезы[0].start if срезы is not None else -1),
                            np.array(срезы[0].stop if срезы is not None else -1),
                            np.array(срезы[1].start if срезы is not None else -1),
                            np.array(срезы[1].stop if срезы is not None else -1)))
        return срезы
    return рамка


def обёртка_круг(родная):
    def круг(a, R):
        ответ = родная(a, R)
        сохранить('круг', (np.array(a, np.uint8, copy=True), np.array(R),
                           np.array(ответ, np.uint8, copy=True)))
        return ответ
    return круг


def обёртка_мениск(родная):
    def мениск(плёнка, R):
        ответ = родная(плёнка, R)
        сохранить('мениск', (np.array(плёнка, np.uint8, copy=True), np.array(R),
                             np.array(ответ, np.uint8, copy=True)))
        return ответ
    return мениск


def обёртка_дыры(родная):
    def дыры(плёнка, R):
        ответ = родная(плёнка, R)
        сохран_ответ = np.zeros(плёнка.shape, np.uint8) if ответ is None else np.array(ответ, np.uint8, copy=True)
        сохранить('дыры', (np.array(плёнка, np.uint8, copy=True), np.array(R),
                           np.array(0 if ответ is None else 1), сохран_ответ))
        return ответ
    return дыры


def обёртка_разлить(родная):
    def разлить(зерно, где, проходов=64):
        ответ = родная(зерно, где, проходов)
        сохранить('разлить', (np.array(зерно, np.uint8, copy=True), np.array(где, np.uint8, copy=True),
                              np.array(проходов), np.array(ответ, np.uint8, copy=True)))
        return ответ
    return разлить


def обёртка_шов(родная):
    def шов(своя, чужая, след_св, след_ч, W):
        ответ = родная(своя, чужая, след_св, след_ч, W)
        сохран_ответ = np.zeros(своя.shape, np.uint8) if ответ is None else np.array(ответ, np.uint8, copy=True)
        сохранить('шов', (np.array(своя, np.uint8, copy=True), np.array(чужая, np.uint8, copy=True),
                          np.array(след_св, np.uint8, copy=True), np.array(след_ч, np.uint8, copy=True),
                          np.array(W),
                          np.array(0 if ответ is None else 1), сохран_ответ))
        return ответ
    return шов


def обёртка_сравнять(родная):
    def сравнять_шов(V2, есть, щель, рядом, чужая, r, W, доля):
        ответ = родная(V2, есть, щель, рядом, чужая, r, W, доля)
        сохранить('сравнять_шов', (np.array(V2, np.float64, copy=True), np.array(есть, np.uint8, copy=True),
                                   np.array(щель, np.uint8, copy=True), np.array(рядом, np.float64, copy=True),
                                   np.array(чужая, np.uint8, copy=True), np.array(r), np.array(W),
                                   np.array(доля), np.array(ответ[0], np.float64, copy=True),
                                   np.array(0 if ответ[1] is None else 1),
                                   np.array(ответ[1] if ответ[1] is None else ответ[1], np.float64, copy=True)))
        return ответ
    return сравнять_шов


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=r'E:\Neural\photocraft\work\733\733_matte_final.png')
    ap.add_argument('--side', type=int, default=400)
    ap.add_argument('--stages', default='1234')
    ap.add_argument('--seed', type=int, default=5)
    ap.add_argument('--limit', type=int, default=300)
    a = ap.parse_args()

    global Лимит
    Лимит = a.limit

    родные = {к: getattr(У, '_' + к) for к in ('рамка', 'круг', 'мениск', 'дыры', 'разлить', 'шов',
                                               'сравнять_шов')}
    У._рамка = обёртка_рамка(родные['рамка'])
    У._круг = обёртка_круг(родные['круг'])
    У._мениск = обёртка_мениск(родные['мениск'])
    У._дыры = обёртка_дыры(родные['дыры'])
    У._разлить = обёртка_разлить(родные['разлить'])
    У._шов = обёртка_шов(родные['шов'])
    У._сравнять_шов = обёртка_сравнять(родные['сравнять_шов'])

    sys.argv = ['paint_copy2.py', '--src', a.src, '--out', os.path.join(ЗДЕСЬ, '_dump_masks'),
                '--side', str(a.side), '--seed', str(a.seed), '--stages', a.stages, '--fast']
    pc.main()

    for к in родные:
        setattr(У, '_' + к, родные[к])

    os.makedirs(os.path.join(ЗДЕСЬ, 'out'), exist_ok=True)
    сохран = {}
    for ключ, список in Записи.items():
        for i, данные in enumerate(список):
            for j, знач in enumerate(данные):
                сохран['%s_%d_%d' % (ключ, i, j)] = знач
    путь = os.path.join(ЗДЕСЬ, 'out', 'mask_dump.npz')
    np.savez_compressed(путь, **сохран)
    print('\nвызовов (сохранено/всего):')
    for к in Записи:
        print('   %-14s %d / %d' % (к, len(Записи[к]), Стат[к]))
    print('→', путь)


if __name__ == '__main__':
    main()
