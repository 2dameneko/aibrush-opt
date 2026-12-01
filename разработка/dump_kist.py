"""Снять НАСТОЯЩИЕ массивы с горячих свёрток движка, чтобы мерить Rust на них, а не на выдуманных.

Обёртывает `укладка._коробка` и `укладка._коробка_цвет` записью первых N вызовов (вход, радиус,
результат) во время настоящего прогона `paint_copy2.py`, и складывает всё в kist_dumps.npz.
Заодно пишет распределение: сколько было вызовов, какие размеры и радиусы.

    python dump_kist.py [--side 700] [--stages 124]
"""
import argparse
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get('AIBRUSH_ENGINE') or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'движок'))

from кисть import укладка                                    # noqa: E402
import paint_copy2 as pc                                     # noqa: E402

ЛИМИТ = {'коробка': 60, 'цвет': 24}
Записи = {'коробка': [], 'цвет': []}
Статистика = {'коробка': {}, 'цвет': {}}

_коробка = укладка._коробка
_коробка_цвет = укладка._коробка_цвет


def учти(ключ, форма, r):
    с = Статистика[ключ]
    к = (tuple(форма), int(r))
    с[к] = с.get(к, 0) + 1


def коробка(a, r):
    результат = _коробка(a, r)
    учти('коробка', a.shape, r)
    if len(Записи['коробка']) < ЛИМИТ['коробка']:
        Записи['коробка'].append((a.copy(), int(r), np.array(результат)))
    return результат


def коробка_цвет(a, r):
    результат = _коробка_цвет(a, r)
    учти('цвет', a.shape, r)
    if len(Записи['цвет']) < ЛИМИТ['цвет']:
        Записи['цвет'].append((a.copy(), int(r), np.array(результат)))
    return результат


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=r'E:\Neural\photocraft\work\733\733_matte_final.png')
    ap.add_argument('--side', type=int, default=700)
    ap.add_argument('--stages', default='124')
    a = ap.parse_args()

    укладка._коробка = коробка
    укладка._коробка_цвет = коробка_цвет
    # укладка ссылается на функции своими именами — подменяем и в модуле, и в месте вызова
    sys.argv = ['paint_copy2.py', '--src', a.src, '--out', os.path.join(ЗДЕСЬ, '_dump_run'),
                '--side', str(a.side), '--seed', '5', '--stages', a.stages, '--fast']
    pc.main()
    укладка._коробка = _коробка
    укладка._коробка_цвет = _коробка_цвет

    сохран = {}
    for ключ, префикс in (('коробка', 'a'), ('цвет', 'ca')):
        for i, (массив, r, ответ) in enumerate(Записи[ключ]):
            сохран['%s_%d' % (префикс, i)] = массив
            сохран['r_%d' % i if ключ == 'коробка' else 'cr_%d' % i] = np.array(r)
            сохран['shape_%d' % i if ключ == 'коробка' else 'cshape_%d' % i] = np.array(массив.shape)
            сохран['out_%d' % i if ключ == 'коробка' else 'cout_%d' % i] = ответ
    путь = os.path.join(ЗДЕСЬ, 'kist_dumps.npz')
    np.savez_compressed(путь, **сохран)
    print('\nзаписано вызовов:', {k: len(v) for k, v in Записи.items()}, '→', путь)
    for ключ, имя in (('коробка', '_коробка'), ('цвет', '_коробка_цвет')):
        всего = sum(Статистика[ключ].values())
        print('\n%s: всего вызовов за прогон %d, верхов (форма, r):' % (имя, всего))
        for (форма, r), n in sorted(Статистика[ключ].items(), key=lambda x: -x[1])[:12]:
            элементы = int(np.prod(форма))
            print('   %-18s r=%-4d × %5d   %.1f МБ/вызов' % (форма, r, n, элементы * 4 / 1e6))


if __name__ == '__main__':
    main()
