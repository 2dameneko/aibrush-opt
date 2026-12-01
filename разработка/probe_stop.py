# -*- coding: utf-8 -*-
"""ГДЕ именно Rust-ядро расходится с эталоном: сверяет состояние после N контактов.

Эталон — транскрипция `chain_step.шаг_контакта(L, стоп=N)` (она совпадает с движком побитово,
`verify_chain.py`), она же умеет остановиться после N контактов. Ядро делает те же N контактов
(`native.СТОП = N`) и сравниваем выходы и состояние ноши/струй/вала. Ни листа, ни пересъёмки
снимка не нужно: один мазок — доли секунды на контакт.

    python probe_stop.py --мазок 67
"""
import argparse
import os
import pickle
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)

import chain_step                                             # noqa: E402
import native                                                 # noqa: E402
import verify_chain as вс                                     # noqa: E402

ВЫХОДЫ = ('капля', 'кс_капли', 'заряд', 'по_сырому', 'по_холсту', 'Вых', 'Сыт', 'Цв', 'Сгус')
СОСТОЯНИЕ = (('ноша', ('объём', 'кс', 'стёрто', 'за_шаг', 'вверх')),
             ('струи', ('в_сыром', 'ношей', 'кс', 'место')), ('вал', ('объём', 'кс')))


def собрать(словарь, n):
    """имя → ndarray: выходы плюс поля состояния (`ноша.объём` и т.п.)

    Поля вида (`Nc`, …) транскрипция заводит через `np.empty` — строки после `n`-й не заполнены,
    сравнивать в них мусор бессмысленно, берём только сделанные контакты.
    """
    поля = {}
    for имя in ВЫХОДЫ:
        значение = словарь.get(имя)
        if isinstance(значение, np.ndarray):
            поля[имя] = значение[:n] if значение.ndim and значение.shape[0] > n else значение
    for имя, список in СОСТОЯНИЕ:
        объект = словарь.get(имя)
        if имя == 'ноша' and объект is None:
            объект = getattr(словарь.get('вал'), 'ноша', None)     # ноша живёт в вале
        for поле in список:
            значение = getattr(объект, поле, None) if объект is not None else None
            if isinstance(значение, np.ndarray):
                поля['%s.%s' % (имя, поле)] = значение
    return поля


def прогнать(мазок, n, ядром):
    L = {k: вс.восстановить(з) for k, з in мазок['вход'].items()}
    if ядром:
        native.СТОП = n
        try:
            наш = native.шаг_контакта(L)
        finally:
            native.СТОП = 0
        if наш is None:
            return None
        L.update(наш)
    else:
        old, native.ЦИКЛ = native.ЦИКЛ, False               # эталон: только Python-транскрипция
        try:
            chain_step.шаг_контакта(L, n)
        finally:
            native.ЦИКЛ = old
    return собрать(L, n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--снимок', default=os.path.join(ЗДЕСЬ, 'out', 'chain_dump.pkl'))
    ap.add_argument('--мазок', type=int, default=67)
    ap.add_argument('--от', type=int, default=1)
    ap.add_argument('--до', type=int, default=0, help='0 — до Nc')
    a = ap.parse_args()
    with open(a.снимок, 'rb') as f:
        д = pickle.load(f)
    мазок = д['мазки'][a.мазок]
    nc = int(мазок['вход']['Nc'])
    до = a.до or nc
    print('мазок %d: Nc=%d · сверяю контакты %d…%d' % (a.мазок, nc, a.от, до))

    расходится = None
    for n in range(a.от, до + 1):
        его = прогнать(мазок, n, ядром=False)
        наше = прогнать(мазок, n, ядром=True)
        if наше is None:
            print('  контакт %3d: ядро отказалось' % n)
            расходится = расходится or n
            continue
        плохие = []
        for имя, значение in его.items():
            а = наше.get(имя)
            if а is None or а.shape != значение.shape or np.array_equal(а, значение):
                continue
            р = ~((а == значение) | (np.isnan(а) & np.isnan(значение)))
            плохие.append('%s (%d, макс %.3e)' % (имя, int(р.sum()),
                          float(np.abs(а - значение)[р].max()) if р.any() else 0.0))
        if плохие:
            print('  контакт %3d: %s' % (n, ', '.join(плохие[:5])))
            расходится = расходится or n
    print('первое расхождение: после %s контактов' % расходится)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
