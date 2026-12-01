# -*- coding: utf-8 -*-
"""Где на самом деле время операторского куска: cProfile по готовому скрипту.

    python -X utf8 op1\\_profil.py op1\\s5_telo.py

Кладка идёт через подменённые Rust-ядра, поэтому профиль показывает долю Python-бока
(массы/поля/маски) и живого пути (`редкий:*` откаты), а не ядра.
"""
import cProfile
import io
import os
import pstats
import runpy
import sys

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
скрипт = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ЗДЕСЬ, 's5_telo.py')

пр = cProfile.Profile()
пр.enable()
sys.argv = [скрипт]
runpy.run_path(скрипт, run_name='__main__')
пр.disable()

поток = io.StringIO()
pstats.Stats(пр, stream=поток).sort_stats('tottime').print_stats(28)
текст = поток.getvalue()
путь = os.path.join(os.path.dirname(ЗДЕСЬ), 'out', 'op1',
                    os.path.splitext(os.path.basename(скрипт))[0] + '_профиль.txt')
with io.open(путь, 'w', encoding='utf-8') as ф:
    ф.write(текст)
print(текст[:4000])
print('профиль →', путь)
