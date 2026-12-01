# -*- coding: utf-8 -*-
"""Снимок НАСТОЯЩИХ вызовов `срастание.Струи.в_плёнку` (входы + ответы) на живом прогоне.

    python dump_plenka.py --side 700 --limit 120 --limit-край 30
Пишет `out/plenka_dump.npz` и печатает, сколько вызовов пришло с `край is None`,
а сколько с `край is not None` — это определяет, какой путь переносить ядром.

Состояние струй (`L`, `в_сыром`, `ношей`, `кс`) сохраняется КАК ЕСТЬ: метод их только
читает. Для вызовов с `край` дополнительно сохраняются ответы `край.кладёт`/`край.доля`
(методы чистые, считаем их до родного вызова — побитово те же числа).
"""

import argparse
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(ЗДЕСЬ)), 'движок'))

import paint_copy2 as pc                                      # noqa: E402
from кисть import срастание                                   # noqa: E402

Записи = []
Лим = 120
ЛимКрай = 30
Стат = 0
СтатНет = 0
СтатКрай = 0


def обёртка(родная):
    def в_плёнку(self, d, ц, i0, i1, f0, f1, г, ii, jj, край):
        global Стат, СтатНет, СтатКрай
        Стат += 1
        есть_край = край is not None
        if есть_край:
            СтатКрай += 1
        else:
            СтатНет += 1
        надо = (len(Записи) < Лим) or (есть_край and СтатКрай <= ЛимКрай)
        с = None
        if надо:
            клада = дола = None
            if есть_край:                                # методы чистые: тот же ответ, что внутри родной
                клада = np.array(край.кладёт(i0, i1, f0, f1, г, ii, jj), np.float64, copy=True)
                дола = np.array(край.доля(i0, i1, f0, f1, г, ii, jj), np.float64, copy=True)
            с = (np.array(d, np.float64, copy=True), np.array(ц, np.float64, copy=True),
                 np.array(i0, np.int64, copy=True), np.array(i1, np.int64, copy=True),
                 np.array(f0, np.float64, copy=True), np.array(f1, np.float64, copy=True),
                 np.array(г, np.int64, copy=True), np.array(ii, np.int64, copy=True),
                 np.array(jj, np.int64, copy=True),
                 np.array(self.L, np.float64, copy=True),
                 np.array(self.в_сыром, np.float64, copy=True),
                 np.array(self.ношей, np.float64, copy=True),
                 np.array(self.кс, np.float64, copy=True),
                 клада, дола)
        ответ = родная(self, d, ц, i0, i1, f0, f1, г, ii, jj, край)
        if с is not None:
            Записи.append((с, (np.array(ответ[0], np.float64, copy=True),
                               np.array(ответ[1], np.float64, copy=True),
                               есть_край,
                               None if not ответ[3] else np.array(ответ[3][0], np.float64, copy=True),
                               np.array(self.обмен, np.float64, copy=True))))
        return ответ
    return в_плёнку


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=os.path.join(ЗДЕСЬ, 'out', 'source',
                        '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png'))
    ap.add_argument('--side', type=int, default=700)
    ap.add_argument('--stages', default='1234')
    ap.add_argument('--seed', type=int, default=5)
    ap.add_argument('--limit', type=int, default=120)
    ap.add_argument('--limit-край', dest='лим_край', type=int, default=30)
    a = ap.parse_args()

    global Лим, ЛимКрай
    Лим = a.limit
    ЛимКрай = a.лим_край

    родная = срастание.Струи.в_плёнку
    срастание.Струи.в_плёнку = обёртка(родная)
    sys.argv = ['paint_copy2.py', '--src', a.src, '--out', os.path.join(ЗДЕСЬ, 'out', '_dump_pl'),
                '--side', str(a.side), '--seed', str(a.seed), '--stages', a.stages, '--fast']
    try:
        pc.main()
    finally:
        срастание.Струи.в_плёнку = родная

    os.makedirs(os.path.join(ЗДЕСЬ, 'out'), exist_ok=True)
    сохран = {}
    for i, ((d, ц, i0, i1, f0, f1, г, ii, jj, L, вс, но, кс, клада, дола),
            (dout, cout, есть_край, крiv, обо)) in enumerate(Записи):
        сохран['d_%d' % i] = d
        сохран['ц_%d' % i] = ц
        сохран['i0_%d' % i] = i0
        сохран['i1_%d' % i] = i1
        сохран['f0_%d' % i] = f0
        сохран['f1_%d' % i] = f1
        сохран['г_%d' % i] = г
        сохран['ii_%d' % i] = ii
        сохран['jj_%d' % i] = jj
        сохран['L_%d' % i] = L
        сохран['всыром_%d' % i] = вс
        сохран['ношей_%d' % i] = но
        сохран['кс_%d' % i] = кс
        сохран['край_%d' % i] = np.array(1 if есть_край else 0, np.int64)
        if клада is not None:
            сохран['клада_%d' % i] = клада
            сохран['дола_%d' % i] = дола
        сохран['dout_%d' % i] = dout
        сохран['cout_%d' % i] = cout
        if крiv is not None:
            сохран['крiv_%d' % i] = крiv
        сохран['обо_%d' % i] = обо
    путь = os.path.join(ЗДЕСЬ, 'out', 'plenka_dump.npz')
    np.savez_compressed(путь, **сохран)

    print('\nв_плёнку: сохранено %d / всего %d → %s' % (len(Записи), Стат, путь))
    print('край is None: %d · край is not None: %d · доля None: %.3f'
          % (СтатНет, СтатКрай, СтатНет / max(Стат, 1)))


if __name__ == '__main__':
    main()
