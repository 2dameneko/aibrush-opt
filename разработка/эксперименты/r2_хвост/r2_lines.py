# -*- coding: utf-8 -*-
"""R2 STOP-0 · статическая сверка тела копии с оригиналом.

Копия (`r2_tail.хвост_гм`) обязана построчно совпадать с хвостом
`stroke_body.мазок_натив` (строки после `_брызги2`), кроме задокументированной
правки — подъёма чистого предиката `_сухая(к, нагрузка)` в начало. Ядерная версия
(`r2_tail.хвост_гм_ядро`) обязана дословно той же строкой вести ВТОРУЮ половину
(`hо_исх = hо` … запись слоя): ядро меняет только первые стадии. Печатает только
расхождения; rc=0 — копия чистая."""
import difflib
import os
import sys

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
РЗ = os.path.abspath(os.path.join(ЗДЕСЬ, '..', '..'))


def строки(файл):
    return open(os.path.join(РЗ, файл), encoding='utf-8').read().splitlines()


def вырез(файл, начало, от=0):
    """строки файла от первой `начало` (не раньше `от`) до ближайшего return хвоста."""
    с = строки(файл)
    a = next(i for i, x in enumerate(с) if i >= от and x.strip().startswith(начало))
    b = next(i for i in range(a, len(с))
             if 'cx0, cy0, cx1, cy1' in с[i] and с[i].strip().startswith('return'))
    return [x.strip() for x in с[a:b + 1]]


def подъём(коп):
    """единственная правка копии: предикат `_сухая(к, нагрузка)` поднят в начало."""
    return [s.replace('and not сухая:', 'and not _сухая(к, нагрузка):') for s in коп]


def сверка(а, б, им_а, им_б):
    разн = 0
    for лин in difflib.unified_diff(а, б, им_а, им_б, lineterm='', n=0):
        if лин.startswith(('+', '-')) and not лин.startswith(('+++', '---')):
            print(лин)
            разн += 1
    print('%-32s строк %3d · %-32s строк %3d · расхождений %d'
          % (им_а, len(а), им_б, len(б), разн))
    return разн


# 1) хвост оригинала и python-копия (первая копия строк в `r2_tail.py`)
ориг = вырез('stroke_body.py', 'V, eps =')
коп = подъём(вырез('r2_tail.py', 'V, eps ='))
плохо = сверка(ориг, коп, 'stroke_body', 'r2_tail.хвост_гм')

# 2) вторая половина: оригинал от `hо_исх = hо` и копия ядерной версии (вторая)
с = строки('r2_tail.py')
места = [i for i, x in enumerate(с) if x.strip().startswith('hо_исх = hо')]
assert len(места) >= 2, 'в r2_tail.py две копии хвоста (питон + ядро), нашлось %d' % len(места)
н = next(i for i, x in enumerate(ориг) if x.startswith('hо_исх = hо'))
плохо += сверка(ориг[н:], подъём(вырез('r2_tail.py', 'hо_исх = hо', от=места[1])),
                'stroke_body (2-я половина)', 'r2_tail.хвост_гм_ядро')

sys.exit(1 if плохо else 0)
