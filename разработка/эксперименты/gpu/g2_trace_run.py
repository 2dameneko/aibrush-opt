# -*- coding: utf-8 -*-
"""G2/STOP-1: трассированный прогон 2800 b085_p20 ПОЛОСАМИ (финишный путь, базис 212.3 с).

Запуск:  python out\\_g2_gpu\\g2_trace_run.py            (из разработки)
         python out\\_g2_gpu\\g2_trace_run.py --смоук    (700 px полосы 4 — быстрая проверка трассы)

Тот же рецепт, что П8 85П: paint_bands.py --side 2800 --seed 11 --stages 1234 --fast
--полосы 14 --ось x --гало 160 --кисть 0.85 --плотность 2.0.
В PYTHONPATH ДО windll_patch подставлен out\\_g2_gpu\\tr (sitecustomize-трассировщик),
KIST_TRACE=1, KIST_TRACE_DIR=out\\_g2_gpu\\trace2800. Стенда не касаемся ничем ещё.
"""
import hashlib
import json
import os
import subprocess
import sys
import time

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))               # out\_g2_gpu
РАЗР = os.path.abspath(os.path.join(ЗДЕСЬ, '..', '..'))          # разработка
PY = r'C:\Users\lekhin\AppData\Local\Temp\opencode\aibrush-venv\Scripts\python.exe'
SRC = os.path.join('out', 'source',
                   '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')


def прогон(смоук=False):
    тр = os.path.join(ЗДЕСЬ, 'trace2800' if not смоук else 'trace700')
    out = os.path.join('out', '_g2_gpu', 'лист_2800_тр' if not смоук else 'лист_700_тр')
    for f in (тр, os.path.join(РАЗР, out)):
        os.makedirs(os.path.join(РАЗР, f) if not os.path.isabs(f) else f, exist_ok=True)
    if not смоук:
        аргс = ['paint_bands.py', '--src', SRC, '--side', '2800', '--seed', '11',
                '--stages', '1234', '--fast', '--полосы', '14', '--ось', 'x',
                '--гало', '160', '--кисть', '0.85', '--плотность', '2.0', '--out', out]
    else:
        аргс = ['paint_bands.py', '--src', SRC, '--side', '700', '--seed', '11',
                '--stages', '1234', '--fast', '--полосы', '4', '--ось', 'x',
                '--гало', '160', '--кисть', '0.85', '--плотность', '2.0', '--out', out]
    env = dict(os.environ,
               PYTHONPATH=r'out\_g2_gpu\tr;..\движок;windll_patch',
               PYTHONIOENCODING='utf-8',
               KIST_TRACE='1', KIST_TRACE_DIR=тр)
    logпуть = os.path.join(ЗДЕСЬ, 'log_тр_2800.txt' if not смоук else 'log_тр_700.txt')
    with open(logпуть, 'w', encoding='utf-8', errors='replace') as log:
        т0 = time.perf_counter()
        p = subprocess.Popen([PY, '-X', 'utf8'] + аргс,
                             cwd=РАЗР, stdout=log, stderr=subprocess.STDOUT, env=env)
        rc = p.wait()
        wall = time.perf_counter() - т0
    х = hashlib.md5()
    копипуть = os.path.join(РАЗР, out, 'copy.png')
    if os.path.exists(копипуть):
        with open(копипуть, 'rb') as f:
            for ч in iter(lambda: f.read(1 << 20), b''):
                х.update(ч)
    строка = dict(wall=round(wall, 1), rc=rc, md5copy=х.hexdigest() or 'НЕТ',
                  трасса=тр, out=out)
    print(строка, flush=True)
    with open(os.path.join(ЗДЕСЬ, 'trace_run_meta.json'), 'w', encoding='utf-8') as f:
        json.dump(строка, f, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    прогон(смоук='--смоук' in sys.argv)
