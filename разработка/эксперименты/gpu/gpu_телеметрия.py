# -*- coding: utf-8 -*-
"""Сэмплер состояния GPU во время прогонов (утилита, не тест).

Зачем: wall-пара по GPU-ветке ничего не значит, если не известно, (а) была ли карта
занята чужим и (б) на какой линии PCIe она сидела ПОД НАГРУЗКОЙ. В idle плата
договаривается до gen1/gen2 и x1 — по этому снимку мерку читать нельзя.

    python -X utf8 gpu_телеметрия.py --вне 900 --сек 1200 --out out\\_gpu_smoke\\телеметрия.csv
    python -X utf8 gpu_телеметрия.py --сводка out\\_gpu_smoke\\телеметрия.csv

Пишется CSV `утил,память_miB,gen,ширина` по строке на интервал; сводка говорит, какая
линия наблюдалась именно в выборках с nonzero utilization (то есть под нашей нагрузкой),
и максимум памяти. Пути всегда приводятся к абсолютным: PowerShell-обёртка с относительным
путём уже теряла файл в домашнем каталоге.
"""
import argparse
import os
import subprocess
import sys
import time

ЗАПРОС = 'utilization.gpu,memory.used,pcie.link.gen.current,pcie.link.width.current'


def снять(индекс):
    out = subprocess.run(
        ['nvidia-smi', '-i', str(индекс), '--query-gpu=' + ЗАПРОС,
         '--format=csv,noheader,nounits'],
        capture_output=True, text=True, timeout=30).stdout.strip()
    return out.splitlines()[0] if out else ''


def писать(путь, индекс, каждые_мс, секунд):
    путь = os.path.abspath(путь)
    d = os.path.dirname(путь)
    if d:
        os.makedirs(d, exist_ok=True)
    край = time.time() + секунд if секунд else None
    n = 0
    with open(путь, 'w', encoding='utf-8') as ф:
        ф.write('утил,память_miB,gen,ширина\n')
        ф.flush()
        while край is None or time.time() < край:
            с = снять(индекс)
            if с:
                ф.write(с + '\n')
                ф.flush()
                n += 1
            time.sleep(каждые_мс / 1000.0)
    print('выборок: %d → %s' % (n, путь))


def сводка(путь):
    с = [x.strip().split(',') for x in open(путь, encoding='utf-8')
         if x.strip() and not x.startswith('утил')]
    rows = []
    for ch in с:
        if len(ch) < 4:
            continue
        try:
            rows.append((int(ch[0]), int(ch[1]), ch[2], ch[3]))
        except ValueError:
            continue
    if not rows:
        sys.exit('в файле нет выборок: ' + путь)
    акт = [r for r in rows if r[0] > 5]
    print('выборок всего %d, с утилитой > 5 %%: %d' % (len(rows), len(акт)))
    print('утилита: макс %d %% · средняя по активным %s' % (
        max(r[0] for r in rows),
        '%d %%' % (sum(r[0] for r in акт) // len(акт)) if акт else 'нет'))
    print('память: макс %d MiB' % max(r[1] for r in rows))
    линии = {}
    for r in (акт or rows):
        линии[(r[2], r[3])] = линии.get((r[2], r[3]), 0) + 1
    print('линии: ' + (' · '.join('gen%s x%s = %d выб.' % (g, w, n)
                                  for (g, w), n in sorted(линии.items()))))
    if акт and all(g in ('1', '2') for (g, _w) in линии):
        print('ВНИМАНИЕ: под нагрузкой линия ниже gen3 — время не измерять, '
              'сначала прогреть карту (y=нагрузка) или проверить слот')


if __name__ == '__main__':
    а = argparse.ArgumentParser()
    а.add_argument('--вне', type=int, default=900, help='интервал выборки, мс')
    а.add_argument('--сек', type=int, default=0, help='сколько секунд писать (0 = до Ctrl-C)')
    а.add_argument('--out', default='телеметрия_gpu.csv')
    а.add_argument('--gpu', type=int, default=0)
    а.add_argument('--сводка')
    о = а.parse_args()
    if о.сводка:
        сводка(о.сводка)
    else:
        писать(о.out, о.gpu, о.вне, о.сек)
