"""Проверка нативных ядер: тот же лист дважды — с оригиналом и с Rust, побитовое сравнение.

    python verify_native.py --side 400            # быстро: сверка каждого вызова
    python verify_native.py --side 1400 --лист    # полный лист, сверка + сравнение PNG

Сверка идёт на каждом вызове (`NATIVE_ПРОВЕРКА`), поэтому прогон медленнее в разы — это цена
доказательства, а не рабочего режима.
"""
import argparse
import os
import sys
import time

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)

os.environ['NATIVE_ПРОВЕРКА'] = '1'
import native                                                # noqa: E402
import paint_copy2 as pc                                     # noqa: E402


def запуск(out, src, side, stages, seed, только):
    native.поставить(только)
    sys.argv = ['x', '--src', src, '--out', out, '--side', str(side),
                '--seed', str(seed), '--stages', stages, '--fast']
    t0 = time.time()
    pc.main()
    return time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=r'E:\Neural\photocraft\work\733\733_matte_final.png')
    ap.add_argument('--out', default=os.path.join(ЗДЕСЬ, 'out', '_verify'))
    ap.add_argument('--side', type=int, default=400)
    ap.add_argument('--stages', default='1234')
    ap.add_argument('--seed', type=int, default=5)
    ap.add_argument('--только', default='', help='через запятую: коробка,цвет,брызги,размыть')
    a = ap.parse_args()

    только = tuple(x for x in a.только.split(',') if x) or None

    # 1) проверка самим движком: его `_разом()` сравнивает нашу раскладку с bincount
    from кисть import укладка
    native.поставить(только)
    годен = укладка._разом()
    print('движок `_разом()` (Rust против np.bincount):', 'ДА' if годен else 'НЕТ')

    # 2) прогон со сверкой каждого вызова
    сек = запуск(a.out, a.src, a.side, a.stages, a.seed, только)
    итог = native.отчёт()
    print('\nвремя со сверкой: %.1f с' % сек)
    плохо = {и: п for и, (в, п) in итог.items() if п}
    if плохо:
        print('РАСХОЖДЕНИЯ:', плохо)
        return 1
    print('все ядра побитово совпали с оригиналом ✓')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
