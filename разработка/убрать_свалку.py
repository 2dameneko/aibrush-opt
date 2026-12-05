# -*- coding: utf-8 -*-
"""Уборка в разработке/out: свалка прогонов 02-04.12, выводы по которым уже в
results.txt / карточки_замеры.jsonl / OPTIMIZATION.md. Листы регенерируются
конвейером за минуты; текстовые журналы и ground truth остаются.

    python -X utf8 убрать_свалку.py [--dry]
"""
import argparse
import os
import shutil
import sys

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
АУТ = os.path.join(ЗДЕСЬ, 'out')

# каталоги в out, которые НЕ трогаем целиком
ЦЕЛИКОМ = {'source', '_пресеты_517'}

# в этих — удаляем только подкаталоги-листы, верхние png (подготовленные
# источники 732) и превью/сравнения остаются
ОЧИСТИТЬ_ЛИСТЫ = {'_пресеты_732', '_пресеты_732_h2880', '_пресеты_732_h2880_кольцо'}
НЕ_ТРОГАТЬ_ВСЕГО = {}  # уточняется ниже: у _кольцо остаётся _сравнение и _превью

# _coord: оставляем журналы/логи (файлы), гало_визуал и канонные карточки
КООРД_КАНОН = {'card_b085_p20_доп_1', 'card_b057_p28_доп_1', 'card_b040_p40_доп_1',
               'card_fast_finish_2800_f32_1', 'гало_визуал'}

КЭШ_ИМЕНА = ('__pycache__', '.pytest_cache')


def размер(путь):
    if os.path.isfile(путь):
        return os.path.getsize(путь)
    с = 0
    for корень, _, файлы in os.walk(путь):
        for ф in файлы:
            try:
                с += os.path.getsize(os.path.join(корень, ф))
            except OSError:
                pass
    return с


def удалить(путь, сухая, счёт):
    с = размер(путь)
    счёт[0] += с
    print('%9.1f МБ  %s' % (с / 1e6, os.path.relpath(путь, ЗДЕСЬ)))
    if not сухая and os.path.exists(путь):
        shutil.rmtree(путь) if os.path.isdir(путь) else os.remove(путь)


def кэш(корень, сухая, счёт):
    for имя, каталоги, _ in os.walk(корень):
        if os.path.basename(имя) in КЭШ_ИМЕНА:
            удалить(имя, сухая, счёт)
            каталоги[:] = []


def главное():
    а = argparse.ArgumentParser()
    а.add_argument('--dry', action='store_true')
    о = а.parse_args()
    счёт = [0]

    print('== out: прогоны не-нужных каталогов ==')
    for имя in sorted(os.listdir(АУТ)):
        путь = os.path.join(АУТ, имя)
        if not os.path.isdir(путь) or имя in ЦЕЛИКОМ or имя in КЭШ_ИМЕНА:
            continue
        if имя == '_coord':
            for под in sorted(os.listdir(путь)):
                п2 = os.path.join(путь, под)
                if os.path.isdir(п2) and под not in КООРД_КАНОН:
                    удалить(п2, о.dry, счёт)
            continue
        if имя in ОЧИСТИТЬ_ЛИСТЫ:
            for под in sorted(os.listdir(путь)):
                п2 = os.path.join(путь, под)
                if not os.path.isdir(п2):
                    continue
                if имя.endswith('кольцо') and под in ('_сравнение', '_превью'):
                    continue
                удалить(п2, о.dry, счёт)
            continue
        if имя == 'СРАВНИ_КРОПЫ' and размер(путь) < 150e6:
            continue  # сравнение кропов, пусть живёт
        удалить(путь, о.dry, счёт)

    print('== app/data: кэш и тестовые джобы ==')
    for под in ('cache', 'crops', 'scaled', 'thumbs', 'out'):
        путь = os.path.join(ЗДЕСЬ, '..', 'app', 'data', под)
        if os.path.isdir(путь):
            удалить(путь, о.dry, счёт)

    print('== app/_p14 (эксперимент прошлой недели) ==')
    удалить(os.path.join(ЗДЕСЬ, '..', 'app', '_p14'), о.dry, счёт)

    print('== __pycache__ / .pytest_cache ==')
    кэш(os.path.join(ЗДЕСЬ, '..'), о.dry, счёт)

    print('\nитог: %.2f ГБ %s' % (счёт[0] / 1e9, '(dry-run, ничего не удалено)'
                                  if о.dry else ''))
    return 0


if __name__ == '__main__':
    sys.exit(главное())
