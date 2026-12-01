# -*- coding: utf-8 -*-
"""Сделать копию листа (npz + журнал) для отдельного прогона, не трогая основной лист.

    python -X utf8 op1\\_fork_sheet.py лист_после_s8 лист_принят_10

Журнал движка сверяет файл с последней строкой `{"saved": ...}` и счётчиком в нём, поэтому копии
нужен свой журнал: копируем исходный журнал целиком и дописываем строку saved с именем копии и
счётчиком, который лежит в npz. Лишние строки после неё движок отсекает сам при загрузке.
"""
import io
import json
import os
import shutil
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
РАБОТА = os.path.join(os.path.dirname(os.path.dirname(ЗДЕСЬ)), 'разработка', 'out', 'op1')
если_нет = sys.argv[1:] or ['лист', 'лист_копия']
источник, цель = если_нет[0], если_нет[1]

нпз_и = os.path.join(РАБОТА, источник + '.npz')
нпз_ц = os.path.join(РАБОТА, цель + '.npz')
жур_и = os.path.join(РАБОТА, источник + '.jsonl')
жур_ц = os.path.join(РАБОТА, цель + '.jsonl')
if not os.path.exists(жур_и):                     # журнал общий на все копии основного листа
    журнал = 'лист'
    Жур_и = os.path.join(РАБОТА, журнал + '.jsonl')
else:
    Жур_и = жур_и

with np.load(нпз_и, allow_pickle=True) as данные:
    мета = json.loads(str(данные['мета'])) if 'мета' in данные else {}
счётчик = мета.get('счётчик')
if счётчик is None:
    raise SystemExit('в %s нет мета.счётчик' % нпз_и)

shutil.copyfile(нпз_и, нпз_ц)
shutil.copyfile(Жур_и, жур_ц)

запись = None
with io.open(жур_ц, encoding='utf-8') as ф:
    for строка in ф:
        if '"saved"' in строка:
            ж = json.loads(строка)
            if ж.get('counter') == счётчик or ж.get('счётчик') == счётчик:
                запись = ж
if запись is None:                                # журнал ушёл вперёд: берём последнюю saved
    with io.open(жур_ц, encoding='utf-8') as ф:
        for строка in ф:
            if '"saved"' in строка:
                запись = json.loads(строка)
    print('нет строки со счётчиком %s — беру последнюю saved (%s)'
          % (счётчик, запись.get('counter')), flush=True)

копия = dict(запись)
копия['saved'] = цель + '.npz'
копия['counter'] = счётчик
if 'счётчик' in копия:
    копия['счётчик'] = счётчик
with io.open(жур_ц, 'rb') as ф:
    ф.seek(-1, os.SEEK_END)
    хвост = ф.read()
with io.open(жур_ц, 'a', encoding='utf-8') as ф:
    if not хвост.endswith(b'\n'):                 # без перевода строки наша строка склеится с последней
        ф.write('\n')
    ф.write(json.dumps(копия, ensure_ascii=False) + '\n')
print('%s → %s (npz %d МБ, журнал %s, счётчик %s)'
      % (источник, цель, os.path.getsize(нпз_ц) // 2 ** 20, жур_ц, счётчик), flush=True)
