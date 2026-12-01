# -*- coding: utf-8 -*-
"""Снимок НАСТОЯЩИХ вызовов хвоста мазка (`укладка.py:2669–2859`) на живом прогоне.

    python dump_stroke_tail.py --side 700 --limit 450 --limit-ком 80 --limit-осел 60

Пишет `out/stroke_tail_dump.npz` (git-игнор) и печатает сводку: сколько вызовов прошло,
сколько из них — редкие/отказные ветки (`_валик_бока` вернул массив как есть, `_зона_кома`
вернула None, `_осел` не тронул плёнку) — они тоже сняты и обязаны совпадать ядром.

Снятые стадии (порядок переноса по `PLAN_STROKE_RUN` §6, шаг 1):
 * `укладка._валик_бока`  — валик по бокам (входы D/с/к/p/расп/Вых/Hг/неровн/i0/i1/f0/f1/ds/W/
   густо/нет, скаляр `сила` и `_острая` считаются теми же функциями движка; выход — D на месте);
 * `укладка._зона_кома`   — зона кома (весь вход и ответ кортежом или None);
 * `укладка._осел`        — оседание кома (V, цвет ДО и ПОСЛЕ, зона, одна).

`_валик_бока` случайных чисел не потребляет (`укладка:1684`), `_зона_кома`/`_осел` — тоже;
PCG-состояния (`rng` — знак валика 2679, `rng_в` — тон гребня 2750) в снимке не нужны, пока
стадии детерминированы; полный кадр хвоста с PCG снимется вместе с переносом всего G–M.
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

Валик = []        # (вход-словарь, выход-D)
Зона = []         # (вход-словарь, ответ)
Осел = []         # (вход-словарь, (V2, ц2))
Сомкнуть = []     # (вход-словарь, выход-плёнка)
Лим = dict(валик=450, зона=80, осел=60, сомкнуть=150)
Стат = dict(валик=0, вал_тот_же=0, вал_ядро15=0, зона=0, зона_нет=0, осел=0, осел_нет=0,
            сомкнуть=0, сомк_тот_же=0)


def копия(a, тип):
    return np.array(a, тип, copy=True)


def обёртка_валик(родная):
    def _валик_бока(D, с, к, p, расп, Вых, Hг, неровн, i0, i1, f0, f1, ds, W, густо, нет):
        Стат['валик'] += 1
        надо = len(Валик) < Лим['валик']
        до = копия(D, np.float64) if надо else None
        ответ = родная(D, с, к, p, расп, Вых, Hг, неровн, i0, i1, f0, f1, ds, W, густо, нет)
        if надо:
            после = копия(D, np.float64)
            тот_же = bool(np.array_equal(до.view(np.uint64), после.view(np.uint64)))
            Стат['вал_тот_же'] += int(тот_же)
            # длина ядра hanning по формуле движка — >15 окно считает BLAS, ядро откажется
            try:
                нк = max(int(round(float(укладка.Ч._ВАЛИК[3]) * float(W) / float(ds))), 1)
            except Exception:
                нк = -1
            Стат['вал_ядро15'] += int(нк > 15)
            острия = float(getattr(к, 'остриё', 1.0))
            Валик.append(dict(
                D=до, out=после, тот_же=тот_же,
                meta=np.array([с.nm, с.nr, 1.0 if к.форма == 'плоская' else 0.0, острия,
                               float(укладка._острая(float(W), острия)), float(ds), float(W),
                               float(густо), 1.0 if нет else 0.0, float(нк),
                               float(D.shape[0]), float(Вых.shape[0]),
                               float(np.count_nonzero(до))], np.float64),
                p=копия(p, np.float64), расп=копия(расп, np.float64),
                Вых=копия(Вых, np.float64), Hг=копия(Hг, np.float64),
                неровн=копия(неровн, np.float64),
                i0=копия(i0, np.int64), i1=копия(i1, np.int64),
                f0=копия(f0, np.float64), f1=копия(f1, np.float64)))
        return ответ
    return _валик_бока


def обёртка_зоны(родная):
    def _зона_кома(ком, D, Xл, Yл, u, bh, bw, W, V):
        Стат['зона'] += 1
        надо = len(Зона) < Лим['зона']
        ответ = родная(ком, D, Xл, Yл, u, bh, bw, W, V)
        if надо:
            Стат['зона_нет'] += int(ответ is None)
            вход = dict(ком=копия(ком, np.float64), D=копия(D, np.float64),
                        Xл=копия(Xл, np.float64), Yл=копия(Yл, np.float64),
                        u=копия(u, np.float64), V=копия(V, np.float64),
                        meta=np.array([bh, bw, float(W)], np.float64))
            вых = None if ответ is None else (
                np.array(ответ[0], np.int64), np.array(ответ[1], np.int64),
                копия(ответ[2], np.uint8), копия(ответ[3], np.int64),
                копия(ответ[4], np.float64))
            Зона.append((вход, вых))
        return ответ
    return _зона_кома


def обёртка_осела(родная):
    def _осел(V, цвет, W, зона, одна=False):
        Стат['осел'] += 1
        надо = len(Осел) < Лим['осел']
        до = копия(V, np.float64) if надо else None
        доц = копия(цвет, np.float64) if (надо and цвет is not None) else None
        ответ = родная(V, цвет, W, зона, одна)
        if надо:
            Стат['осел_нет'] += int(ответ[0] is V and (цвет is None or ответ[1] is цвет))
            zh = zw = 0
            маска = прядь = путь = None
            if зона is not None:
                zh, zw = зона[2].shape
                маска, прядь, путь = (копия(зона[2], np.uint8), копия(зона[3], np.int64),
                                      копия(зона[4], np.float64))
            Осел.append((dict(V=до, ц=доц, зона_мету=np.array(
                            [1.0 if зона is not None else 0.0, 1.0 if одна else 0.0, float(W),
                             -1.0 if зона is None else зона[0], -1.0 if зона is None else зона[1],
                             zh, zw], np.float64),
                        маска=маска, прядь=прядь, путь=путь),
                        (копия(ответ[0], np.float64),
                         None if ответ[1] is None else копия(ответ[1], np.float64))))
        return ответ
    return _осел


def обёртка_сомкнут(родная):
    def _сомкнуть(V_р, низ, сух, текуче, разбавитель=0.0):
        Стат['сомкнуть'] += 1
        надо = len(Сомкнуть) < Лим['сомкнуть']
        до = копия(V_р, np.float64) if надо else None
        ответ = родная(V_р, низ, сух, текуче, разбавитель)
        if надо:
            тот_же = ответ is V_р
            Стат['сомк_тот_же'] += int(тот_же)
            Сомкнуть.append(dict(V_р=до, низ=копия(низ, np.float64), сух=копия(сух, np.float64),
                                 meta=np.array([float(текуче), float(разбавитель or 0.0),
                                                float(укладка.Ч._ММ), 1.0 if тот_же else 0.0],
                                               np.float64),
                                 out=копия(ответ, np.float64)))
        return ответ
    return _сомкнуть


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=os.path.join(ЗДЕСЬ, 'out', 'source',
                        '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png'))
    ap.add_argument('--side', type=int, default=700)
    ap.add_argument('--stages', default='1234')
    ap.add_argument('--seed', type=int, default=5)
    ap.add_argument('--limit', type=int, default=450, help='снять вызовов `_валик_бока`')
    ap.add_argument('--limit-ком', dest='лим_зона', type=int, default=80)
    ap.add_argument('--limit-осел', dest='лим_осел', type=int, default=60)
    a = ap.parse_args()

    Лим['валик'], Лим['зона'], Лим['осел'] = a.limit, a.лим_зона, a.лим_осел

    родн = (укладка._валик_бока, укладка._зона_кома, укладка._осел, укладка._сомкнуть)
    # ядро `kistbox` внутри `pc.main` подменило бы эти стадии — снимать надо родные вызовы
    os.environ['KIST_ВАЛИК'] = '0'
    os.environ['KIST_ЗОНА'] = '0'
    os.environ['KIST_ОСЕЛ'] = '0'
    os.environ['KIST_СОМКНУТ'] = '0'
    укладка._валик_бока = обёртка_валик(родн[0])
    укладка._зона_кома = обёртка_зоны(родн[1])
    укладка._осел = обёртка_осела(родн[2])
    укладка._сомкнуть = обёртка_сомкнут(родн[3])
    sys.argv = ['paint_copy2.py', '--src', a.src, '--out', os.path.join(ЗДЕСЬ, 'out', '_dump_stail'),
                '--side', str(a.side), '--seed', str(a.seed), '--stages', a.stages, '--fast']
    try:
        pc.main()
    finally:
        укладка._валик_бока, укладка._зона_кома, укладка._осел, укладка._сомкнуть = родн

    сохран = {'ВАЛИК': np.array([float(x) for x in укладка.Ч._ВАЛИК], np.float64),
              'СМЫК': np.array([float(x) for x in укладка.Ч._СМЫК], np.float64)}
    for i, з in enumerate(Валик):
        for имя in ('D', 'out', 'p', 'расп', 'Вых', 'Hг', 'неровн', 'i0', 'i1', 'f0', 'f1', 'meta'):
            сохран['в.%s_%d' % (имя, i)] = з[имя]
        сохран['в.тот_же_%d' % i] = np.array(1 if з['тот_же'] else 0, np.int64)
    for i, (вх, вых) in enumerate(Зона):
        for имя, а in вх.items():
            сохран['з.%s_%d' % (имя, i)] = а
        сохран['з.есть_%d' % i] = np.array(1 if вых is not None else 0, np.int64)
        if вых is not None:
            for имя, а in zip(('y0', 'x0', 'маска', 'прядь', 'путь'), вых):
                сохран['з.о.%s_%d' % (имя, i)] = а
    for i, (вх, вых) in enumerate(Осел):
        for имя, а in вх.items():
            if а is not None:
                сохран['с.%s_%d' % (имя, i)] = а
        сохран['с.о.V_%d' % i] = вых[0]
        if вых[1] is not None:
            сохран['с.о.ц_%d' % i] = вых[1]
    for i, з in enumerate(Сомкнуть):
        for имя in ('V_р', 'низ', 'сух', 'meta', 'out'):
            сохран['ф.%s_%d' % (имя, i)] = з[имя]
    путь = os.path.join(ЗДЕСЬ, 'out', 'stroke_tail_dump.npz')
    os.makedirs(os.path.dirname(путь), exist_ok=True)
    np.savez_compressed(путь, **сохран)

    print('\nснято: _валик_бока %d из %d (тот же массив — редких %d, с ядром hanning > 15: %d)'
          % (len(Валик), Стат['валик'], Стат['вал_тот_же'], Стат['вал_ядро15']))
    print('       _зона_кома %d из %d (None: %d)' % (len(Зона), Стат['зона'], Стат['зона_нет']))
    print('       _осел %d из %d (не тронул: %d)' % (len(Осел), Стат['осел'], Стат['осел_нет']))
    print('       _сомкнуть %d из %d (без шагов/рамки: %d)'
          % (len(Сомкнуть), Стат['сомкнуть'], Стат['сомк_тот_же']))
    print('       → %s' % путь)


if __name__ == '__main__':
    main()
