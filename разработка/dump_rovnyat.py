# -*- coding: utf-8 -*-
"""Снимок реальных вызовов `_ровнять` (+ `_шов`, `_дыры`, `_разлить`, `_мениск`, `_круг`, `_рамка`):
что живёт на живом листе, какие ветки, формы, типы.

    python dump_rovnyat.py --side 700
    python dump_rovnyat.py --side 700 --full 8      # + сохранить 8 вызовов целиком в npz

Пишет `out/rovnyat_dump.pkl` (статистика) и, с `--full`, `out/rovnyat_full.npz` (входы/выходы).
"""
import argparse
import os
import pickle
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)
sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))

from кисть import укладка as У                              # noqa: E402
import paint_copy2 as pc                                     # noqa: E402

Стат = {'ровнять': 0, 'шов': 0, 'дыры': 0, 'разлить': 0, 'мениск': 0, 'круг': 0, 'рамка': 0,
        'сравнять_шов': 0, 'тон_набора': 0, 'коробка': 0, 'коробка_цвет': 0}

Подписи = {'ровнять': {}, 'шов': {}}      # подпись ветки → сколько раз
Формы = {'ровнять': {}, 'шов': {}}
Полные = []
ЛИМИТ = 0
счёт_вызовов = [0]


def подпись_ровнять(V, цвет, W, доля, тау, рядом, ц_рядом, трогает, след, краски):
    ч = []
    ч.append('V=%s/%s' % (type(V).__name__, getattr(V, 'dtype', '-')))
    ч.append('ц=%s' % (getattr(цвет, 'dtype', '-')))
    ч.append('рядом=%s' % (getattr(рядом, 'dtype', '-') if рядом is not None else 'None'))
    ч.append('ц_рядом=%s' % (getattr(ц_рядом, 'dtype', '-') if ц_рядом is not None else 'None'))
    ч.append('трогает=%s' % (getattr(трогает, 'dtype', '-') if трогает is not None else 'None'))
    ч.append('след=%s' % (getattr(след, 'dtype', '-') if след is not None else 'None'))
    ч.append('краски=%s' % ('None' if краски is None else '%d' % len(краски)))
    return '·'.join(ч)


def обёртка_ровнять(родная):
    def ровнять(V, цвет, W, доля, тау, рядом=None, ц_рядом=None, трогает=None, след=None, краски=None):
        Стат['ровнять'] += 1
        счёт_вызовов[0] += 1
        п = подпись_ровнять(V, цвет, W, доля, тау, рядом, ц_рядом, трогает, след, краски)
        Подписи['ровнять'][п] = Подписи['ровнять'].get(п, 0) + 1
        ф = '%s+%s' % (tuple(getattr(V, 'shape', ())), tuple(getattr(цвет, 'shape', ())))
        Формы['ровнять'][ф] = Формы['ровнять'].get(ф, 0) + 1
        надо = len(Полные) < LИМИТ
        сохраним = None
        if надо:
            сохраним = (V.copy(), цвет.copy(), W, доля, тау,
                        None if рядом is None else рядом.copy(),
                        None if ц_рядом is None else ц_рядом.copy(),
                        None if трогает is None else трогает.copy(),
                        None if след is None else след.copy(),
                        None if краски is None else np.array(краски))
        ответ = родная(V, цвет, W, доля, тау, рядом, ц_рядом, трогает, след, краски)
        if сохраним is not None:
            # `цвет` правится на месте — эталон это цвет ПОСЛЕ вызова
            Полные.append((сохраним, (ответ[0].copy(), None if ответ[1] is None else ответ[1].copy(),
                                       цвет.copy())))
        return ответ
    return ровнять


def обёртка(имя, ключ, родная):
    def ш(x, *арг, **кв):
        Стат[ключ] += 1
        return родная(x, *арг, **кв)
    return ш


def обёртка_шов(родная):
    def шов(своя, чужая, след_св, след_ч, W):
        Стат['шов'] += 1
        п = '%s/%s/%s/%s/W=%s' % (getattr(своя, 'dtype', '-'), getattr(чужая, 'dtype', '-'),
                                  getattr(след_св, 'dtype', '-'), getattr(след_ч, 'dtype', '-'), W)
        Подписи['шов'][п] = Подписи['шов'].get(п, 0) + 1
        Формы['шов'][tuple(своя.shape)] = Формы['шов'].get(tuple(своя.shape), 0) + 1
        ответ = родная(своя, чужая, след_св, след_ч, W)
        return ответ
    return шов


def обёртка_сравнять(родная):
    def сравнять_шов(V2, есть, щель, рядом, чужая, r, W, доля):
        Стат['сравнять_шов'] += 1
        return родная(V2, есть, щель, рядом, чужая, r, W, доля)
    return сравнять_шов


def обёртка_тон_набора(родная):
    def тон_набора(цв, где, V, V2, краски, rц, r, доля):
        Стат['тон_набора'] += 1
        return родная(цв, где, V, V2, краски, rц, r, доля)
    return тон_набора


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=r'E:\Neural\photocraft\work\733\733_matte_final.png')
    ap.add_argument('--side', type=int, default=700)
    ap.add_argument('--stages', default='1234')
    ap.add_argument('--seed', type=int, default=5)
    ap.add_argument('--full', type=int, default=0)
    a = ap.parse_args()

    global LИМИТ
    LИМИТ = a.full

    родные = {'ровнять': У._ровнять, 'шов': У._шов, 'дыры': У._дыры, 'разлить': У._разлить,
              'мениск': У._мениск, 'круг': У._круг, 'рамка': У._рамка,
              'сравнять_шов': У._сравнять_шов, 'тон_набора': У._тон_набора,
              'коробка': У._коробка, 'коробка_цвет': У._коробка_цвет}

    У._ровнять = обёртка_ровнять(родные['ровнять'])
    У._шов = обёртка_шов(родные['шов'])
    У._сравнять_шов = обёртка_сравнять(родные['сравнять_шов'])
    У._тон_набора = обёртка_тон_набора(родные['тон_набора'])
    У._дыры = обёртка('_дыры', 'дыры', родные['дыры'])
    У._разлить = обёртка('_разлить', 'разлить', родные['разлить'])
    У._мениск = обёртка('_мениск', 'мениск', родные['мениск'])
    У._круг = обёртка('_круг', 'круг', родные['круг'])
    У._рамка = обёртка('_рамка', 'рамка', родные['рамка'])

    sys.argv = ['paint_copy2.py', '--src', a.src, '--out', os.path.join(ЗДЕСЬ, '_dump_rov'),
                '--side', str(a.side), '--seed', str(a.seed), '--stages', a.stages, '--fast']
    pc.main()

    for имя in родные:
        setattr(У, '_' + имя if not имя.startswith('_') else имя, родные[имя])

    os.makedirs(os.path.join(ЗДЕСЬ, 'out'), exist_ok=True)
    путь = os.path.join(ЗДЕСЬ, 'out', 'rovnyat_dump.pkl')
    with open(путь, 'wb') as ф:
        pickle.dump({'стат': Стат, 'подписи': Подписи, 'формы': Формы}, ф, protocol=4)
    print('\n=== счёт ===')
    for к, v in sorted(Стат.items()):
        print('   %-14s %d' % (к, v))
    print('\n=== подписи ровнять ===')
    for p, v in sorted(Подписи['ровнять'].items(), key=lambda x: -x[1]):
        print('   %5d  %s' % (v, p[:150]))
    print('\n=== формы ровнять ===')
    for p, v in sorted(Формы['ровнять'].items(), key=lambda x: -x[1])[:10]:
        print('   %5d  %s' % (v, p))
    print('\n=== подписи шов ===')
    for p, v in sorted(Подписи['шов'].items(), key=lambda x: -x[1])[:6]:
        print('   %5d  %s' % (v, p[:150]))

    if Полные:
        сохран = {}
        for i, ((V, ц, W, доля, тау, ряд, цр, тр, сл, кр), (V2, ушло, ц_после)) in enumerate(Полные):
            сохран['V_%d' % i] = V
            сохран['ц_%d' % i] = ц
            сохран['W%d' % i] = np.array(W)
            сохран['доля_%d' % i] = np.array(доля)
            сохран['тау_%d' % i] = np.array(тау)
            for имя, знач in (('рядом', ряд), ('ц_рядом', цр), ('трогает', тр), ('след', сл), ('краски', кр)):
                if знач is not None:
                    сохран['%s_%d' % (имя, i)] = знач
            сохран['V2_%d' % i] = V2
            сохран['ц_после_%d' % i] = ц_после
            if ушло is not None:
                сохран['ушло_%d' % i] = ушло
        путь2 = os.path.join(ЗДЕСЬ, 'out', 'rovnyat_full.npz')
        np.savez_compressed(путь2, **сохран)
        print('\nполные вызовы →', путь2, '(%d)' % len(Полные))


if __name__ == '__main__':
    main()
