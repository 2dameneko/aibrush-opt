# -*- coding: utf-8 -*-
"""Что лежит в снимке цикла контактов (`dump_chain.py`) — форма входов и выходов."""
import pickle
import sys

import numpy as np

путь = sys.argv[1] if len(sys.argv) > 1 else 'out/chain_dump.pkl'
д = pickle.load(open(путь, 'rb'))
маз = д['мазки'][0]
print('мазков в снимке: %d · сторона %s · сид %s' % (len(д['мазки']), д.get('side'), д.get('seed')))
print('\nВХОД первого мазка:')
для = маз['вход']
for k in sorted(для):
    з = для[k]
    if type(з) is np.ndarray:
        print('  %-14s массив  %-9s %-14s' % (k, з.dtype, з.shape))
    elif isinstance(з, dict):
        поля = [p for p in з if p != '__класс__']
        print('  %-14s объект  %-12s поля(%d): %s' % (k, з.get('__класс__'), len(поля),
                                                      ', '.join(map(str, поля[:12]))))
    elif з is None:
        print('  %-14s — нет' % k)
    else:
        print('  %-14s %r' % (k, з))
print('\nВЫХОД первого мазка:')
for k, з in маз['выход'].items():
    print('  %-14s %s' % (k, '%s %s' % (з.dtype, з.shape) if type(з) is np.ndarray else repr(з)))
print('\nпо всем снятым мазкам — что живо в цикле (None = выключено на этом мазке):')
for k in ('скупо', 'рвёт', 'загрузка', 'тонко', 'жилка', 'цепляет', 'стыки', 'край', 'в_сыром',
          'обмен', 'мяг', 'вал', 'струи', 'берёт', 'есть_краска', 'живая'):
    что = []
    for м in д['мазки']:
        з = м['вход'].get(k, '<нет>')
        if isinstance(з, str):
            что.append(з)
        elif isinstance(з, dict):
            что.append('объект:' + str(з.get('__класс__')))
        elif type(з) is np.ndarray:
            что.append('массив')
        else:
            что.append(str(з))
    итог = {}
    for з in что:
        итог[з] = итог.get(з, 0) + 1
    print('  %-12s %s' % (k, ' · '.join('%s ×%d' % kv for kv in sorted(итог.items()))))
