# -*- coding: utf-8 -*-
"""Копии журнала для прогонов на копии холста: дописать строку saved с новым именем.

    python -X utf8 op1\\_fork_journal.py лист лист_профиль
"""
import io
import json
import os
import sys

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
РАБОТА = os.path.join(os.path.dirname(os.path.dirname(ЗДЕСЬ)), 'разработка', 'out', 'op1')
исх, цел = sys.argv[1] if len(sys.argv) > 1 else 'лист', sys.argv[2] if len(sys.argv) > 2 else 'лист_профиль'

путь_ц = os.path.join(РАБОТА, цел + '.jsonl')
if not os.path.exists(путь_ц):
    with io.open(os.path.join(РАБОТА, исх + '.jsonl'), encoding='utf-8') as ф:
        данные = ф.read()
    with io.open(путь_ц, 'w', encoding='utf-8') as ф:
        ф.write(данные)

последняя = None
with io.open(путь_ц, encoding='utf-8') as ф:
    for строка in ф:
        if '"saved"' in строка:
            последняя = json.loads(строка)
if последняя is None:
    raise SystemExit('в %s нет строки saved' % путь_ц)
запись = dict(последняя, saved=цел + '.npz')
with io.open(путь_ц, 'a', encoding='utf-8') as ф:
    ф.write('\n' + json.dumps(запись, ensure_ascii=False))
print('журнал %s: строка saved для %s.npz, счётчик %s' % (путь_ц, цел, запись.get('counter')), flush=True)
