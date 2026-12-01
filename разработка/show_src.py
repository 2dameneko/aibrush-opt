# -*- coding: utf-8 -*-
"""Показать исходник нужных функций движка — чтобы не гонять `python -c` с опечатками.

    python show_src.py укладка:_узкая_краска,=_обойма мягкая:втирает,делят
    python show_src.py --строк 40 срастание:вмещает
"""
import argparse
import glob
import io
import os
import re
import sys

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
КИСТЬ = os.path.join(os.path.dirname(ЗДЕСЬ), 'движок', 'кисть')


def показать(модуль, имена, limit=60):
    файлы = glob.glob(os.path.join(КИСТЬ, модуль + '.py'))
    if not файлы:
        print('нет модуля %s' % модуль)
        return
    с = io.open(файлы[0], encoding='utf-8').read().split('\n')
    for имя in имена:
        нашли = False
        for i, л in enumerate(с):
            if re.match(r'\s*def %s\(' % re.escape(имя), л):
                j = i + 1
                while j < len(с) and not re.match(r'(def |class |@|\s{4}def )', с[j]):
                    j += 1
                print('#### %s.py:%d  %s  (%d строк)' % (модуль, i + 1, имя, j - i))
                print('\n'.join(с[i:min(j, i + limit)]))
                print()
                нашли = True
                break
        if not нашли:
            print('#### %s.py: %s — не найдено' % (модуль, имя))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--строк', type=int, default=60)
    ap.add_argument('цели', nargs='+', help='модуль:имя[,имя…]')
    a = ap.parse_args()
    for цель in a.цели:
        модуль, _, имена = цель.partition(':')
        показать(модуль, [x for x in имена.split(',') if x], a.строк)


if __name__ == '__main__':
    main()
