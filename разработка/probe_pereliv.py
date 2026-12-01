# -*- coding: utf-8 -*-
"""Сколько раз за лист срабатывает ветка «вала» в `Вал.перелив`.

Нужно, чтобы побитовая сверкаmeaning'ла: если `лишнее` никогда не nonzero, то и парная сумма
(самая рискованная часть ядра) не проверялась. Считаем вызовы ядра и те, где после вызова на
вал записан ненулевой объём.

    python probe_pereliv.py [--side 400]
"""
import argparse
import os
import sys

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)

import paint_copy2 as pc                                     # noqa: E402
import native                                                # noqa: E402

счёт = {'вызовов': 0, 'с валом': 0, 'с ношей': 0}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=r'E:\Neural\photocraft\work\733\733_matte_final.png')
    ap.add_argument('--out', default=os.path.join(ЗДЕСЬ, 'out', '_probe_pereliv'))
    ap.add_argument('--side', type=int, default=400)
    ap.add_argument('--seed', type=int, default=5)
    a = ap.parse_args()

    native.поставить()
    родной = native._перелив

    def с_счётом(вал, c, новая, полная, чужая, кс_холста, родная, место=None):
        ответ = родной(вал, c, новая, полная, чужая, кс_холста, родная, место)
        счёт['вызовов'] += 1
        try:
            if float(вал.объём[c].sum()) != 0.0:
                счёт['с валом'] += 1
            if float(вал.ноша.объём.sum()) != 0.0:
                счёт['с ношей'] += 1
        except Exception:
            pass
        return ответ

    native._перелив = с_счётом
    sys.argv = ['x', '--src', a.src, '--out', a.out, '--side', str(a.side),
                '--seed', str(a.seed), '--stages', '1234', '--fast']
    pc.main()
    print('\n`Вал.перелив`: %d вызовов · вал записан в %d (%.1f %%) · ноша nonzero в %d (%.1f %%)'
          % (счёт['вызовов'], счёт['с валом'], 100.0 * счёт['с валом'] / max(счёт['вызовов'], 1),
             счёт['с ношей'], 100.0 * счёт['с ношей'] / max(счёт['вызовов'], 1)))


if __name__ == '__main__':
    main()
