# -*- coding: utf-8 -*-
"""Зовёт ядро цикла контактов напрямую по снимку и говорит, сколько мазков прошло через него.

`verify_chain.py` сверяет побитово, но побитово проходит и откат на Python-транскрипцию — здесь
видно, сколько мазков реально сделал Rust и почему отдал отказ на остальных.

    python probe_chain.py [--мазков 99]
"""
import argparse
import ctypes
import os
import pickle
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)

import native                                                # noqa: E402
import verify_chain as вс                                    # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--снимок', default=os.path.join(ЗДЕСЬ, 'out', 'chain_dump.pkl'))
    ap.add_argument('--мазков', type=int, default=99)
    a = ap.parse_args()
    with open(a.снимок, 'rb') as f:
        д = pickle.load(f)

    сч = {'ядро': 0, 'отказ': 0}
    причины = {}
    for n, мазок in enumerate(д['мазки'][:a.мазков]):
        L = {k: вс.восстановить(з) for k, з in мазок['вход'].items()}
        эталон = мазок['выход']
        # считаем, сколько раз ядро реально позвалось: ловим момент перед ctypes-вызовом
        родной = native.шаг_контакта

        def счесть(Локаль, _родной=родной):
            наш = _родной(Локаль)
            сч['ядро' if наш is not None else 'отказ'] += 1
            if наш is None:
                имя = next((k for k in native._РЕДКИЕ if k in Локаль and Локаль[k] is not None),
                           'не_годны')
                причины[имя] = причины.get(имя, 0) + 1
            return наш
        native.шаг_контакта = счесть
        try:
            import chain_step
            имена = chain_step.шаг_контакта(L)
        finally:
            native.шаг_контакта = родной
        плохие = []
        for имя in имена:
            наше, его = L.get(имя), эталон.get(имя)
            if наше is None or его is None:
                if наше is not его:
                    плохие.append(имя + ' (нет)')
                continue
            наше, его = np.asarray(наше), np.asarray(его)
            if наше.shape != его.shape or not np.array_equal(наше, его):
                плохие.append(имя)
        if плохие:
            print('  мазок %d: НЕ побитово: %s' % (n, ', '.join(плохие)))
    print('через ядро: %d · откат на Python: %d' % (сч['ядро'], сч['отказ']))
    if причины:
        print('причины откатов:', ', '.join('%s ×%d' % kv for kv in sorted(причины.items())))


if __name__ == '__main__':
    main()
