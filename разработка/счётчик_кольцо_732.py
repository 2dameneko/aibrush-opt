# -*- coding: utf-8 -*-
"""Сколько крапин осталось на 732 после правила движка, против листа до правила.

Считает ТЕМ ЖЕ детектором, которым была пост-чистка «светлое кольцо» (убрать_точки.py,
режим кольца: блоб ≤150 px, вытянутость ≤5, кольцо 7 px на 70 % яркого), — то есть это
ровно «объём работы, который ещё оставался бы пост-чистке». Считает по зонам полного
кадра 3843×2880: лицо и второй глаз (координаты те же, что в вечере разбора крапин).

    python -X utf8 счётчик_кольцо_732.py
"""
import os
import subprocess
import sys
import tempfile

from PIL import Image

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
СТАРОЕ = os.path.join(ЗДЕСЬ, 'out', '_пресеты_732_h2880')
ЧИСТО = r'D:\Neural\log\!Ready\04 Karyl\701-750\732\airbrush\4k\for_blend\чистые_итог'
НОВОЕ = os.path.join(ЗДЕСЬ, 'out', '_пресеты_732_h2880_кольцо')
ЧИСТИЛЬКА = os.path.join(ЗДЕСЬ, 'убрать_точки.py')
ПИП = sys.executable

ПРЕСЕТЫ = ('b085_p20', 'b057_p28', 'b040_p40')
ЗОНЫ = dict(                        # полный кадр 3843×2880
    лицо=(2500, 700, 3700, 1900),
    второй_глаз=(3000, 1350, 3650, 2000),
)
НАСТРОЙКА = ['--dark', '18', '--max-px', '150', '--элонгация', '5',
             '--кольцо-светлое', '0.7', '--кольцо-ширина', '7', '--яркий', '150']


def посчитать(путь_кропа, каталог):
    out = os.path.join(каталог, 'clean.png')
    р = subprocess.run([ПИП, '-X', 'utf8', ЧИСТИЛЬКА, '--src', путь_кропа, '--out', out]
                       + НАСТРОЙКА, cwd=ЗДЕСЬ, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    for с in (р.stdout or '').splitlines():
        if 'крапин найдено' in с:
            return int(с.split('крапин найдено:')[1].split('·')[0].strip())
    raise RuntimeError('детектор молчит: %r' % ((р.stdout or '') + (р.stderr or '')[-400:],))


def кроп(источник, рамка, каталог, имя):
    путь = os.path.join(каталог, имя + '.png')
    Image.open(источник).convert('RGB').crop(рамка).save(путь)
    return путь


print('%-11s %-12s %10s %10s %10s %8s' % ('пресет', 'зона', 'лист до', 'пост-чистка', 'правило', 'доля'))
with tempfile.TemporaryDirectory() as каталог:
    for пресет in ПРЕСЕТЫ:
        листы = [os.path.join(СТАРОЕ, пресет, 'copy_flat.png'),
                 os.path.join(ЧИСТО, '%s_copy_flat.png' % пресет),
                 os.path.join(НОВОЕ, пресет, 'copy_flat.png')]
        for ф in листы:
            if not os.path.exists(ф):
                raise SystemExit('нет листа: %s' % ф)
        for зона, rect in ЗОНЫ.items():
            с = []
            for н, ф in enumerate(листы):
                с.append(посчитать(кроп(ф, rect, каталог, 'л%d' % н), каталог))
            доля = 100.0 * с[2] / с[0] if с[0] else 0.0
            print('%-11s %-12s %10d %10d %10d %7.0f %%'
                  % (пресет, зона, с[0], с[1], с[2], доля), flush=True)
