# -*- coding: utf-8 -*-
"""Разбор расхождения `кс_капли` между Rust-ядром цикла и движком — по гребням и контактам.

    python diff_kaplya.py [--мазок 0]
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--снимок', default=os.path.join(ЗДЕСЬ, 'out', 'chain_dump.pkl'))
    ap.add_argument('--мазок', type=int, default=0)
    a = ap.parse_args()
    with open(a.снимок, 'rb') as f:
        д = pickle.load(f)
    мазок = д['мазки'][a.мазок]
    эталон = мазок['выход']
    L = {k: вс.восстановить(з) for k, з in мазок['вход'].items()}
    наш = native.шаг_контакта(L)
    print('ядро:', 'сделало' if наш is not None else 'отказалось')
    if наш is None:
        return 1
    наше, его = наш['кс_капли'], эталон['кс_капли']
    р = ~((наше == его) | (np.isnan(наше) & np.isnan(его)))
    print('кс_капли: расходится %d из %d · макс %.3e' % (р.sum(), р.size,
          float(np.abs(наше - его)[р].max()) if р.any() else 0.0))
    по_гребням = р.sum(axis=1)
    for г in np.nonzero(по_гребням)[0][:6]:
        print('  гребень %d: %d каналов · наше %s его %s'
              % (г, по_гребням[г],
                 np.array2string(наше[г][:4], precision=6),
                 np.array2string(его[г][:4], precision=6)))
    print('  капля наше', np.array2string(наш['капля'][:6], precision=4))
    print('  капля его ', np.array2string(эталон['капля'][:6], precision=4))
    ноша = L.get('вал')
    if ноша is not None and getattr(ноша, 'ноша', None) is not None:
        н = ноша.ноша
        print('  ноша объём', np.array2string(н.объём[:6], precision=4),
              'стёрто', np.array2string(getattr(н, 'стёрто', np.zeros(6))[:6], precision=4))
    e = мазок['все_на_выходе']
    print('  движок на выходе: капля', np.array2string(np.asarray(e['капля'])[:6], precision=4))
    print('  капля наша == движку:', np.array_equal(наш['капля'], np.asarray(e['капля'])))
    print('  кs наша == движку:', np.array_equal(наш['кс_капли'], np.asarray(e['кс_капли'])))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
