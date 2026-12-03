# -*- coding: utf-8 -*-
"""G2/STOP-2: парный прогон 2800 b085_p20 (полосы 14): дефолт vs KIST_GPU=1, череда.

    aibrush-venv\\python.exe -X utf8 out\\_g2_gpu\\g2_pair2800.py [порядок]
"""
import hashlib
import json
import os
import subprocess
import sys
import time

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
РАЗР = os.path.abspath(os.path.join(ЗДЕСЬ, '..', '..'))
PY = r'C:\Users\lekhin\AppData\Local\Temp\opencode\aibrush-venv\Scripts\python.exe'
SRC = os.path.join('out', 'source',
                   '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')


def md5ф(п):
    h = hashlib.md5()
    with open(п, 'rb') as f:
        for ч in iter(lambda: f.read(1 << 20), b''):
            h.update(ч)
    return h.hexdigest()


def прогон(имя, gpu):
    out = os.path.join('out', '_g2_gpu', имя)
    env = dict(os.environ, PYTHONPATH=r'..\движок;windll_patch',
               PYTHONIOENCODING='utf-8', KIST_GPU='1' if gpu else '0')
    with open(os.path.join(ЗДЕСЬ, 'log_%s.txt' % имя), 'w', encoding='utf-8',
              errors='replace') as лог:
        т0 = time.perf_counter()
        р = subprocess.run(
            [PY, '-X', 'utf8', 'paint_bands.py', '--src', SRC, '--side', '2800',
             '--seed', '11', '--stages', '1234', '--fast', '--полосы', '14',
             '--ось', 'x', '--гало', '160', '--кисть', '0.85', '--плотность', '2.0',
             '--out', out],
            cwd=РАЗР, stdout=лог, stderr=subprocess.STDOUT, env=env)
        wall = time.perf_counter() - т0
    рез = dict(имя=имя, gpu=gpu, wall=round(wall, 1), rc=р.returncode)
    копия = os.path.join(РАЗР, out, 'copy.png')
    if os.path.exists(копия):
        рез['md5copy'] = md5ф(копия)
    print(рез, flush=True)
    return рез


if __name__ == '__main__':
    порядок = sys.argv[1] if len(sys.argv) > 1 else 'ДГ'
    итоги = []
    for р_реж in порядок:
        итоги.append(прогон('лист_2800_%s' % ('gpu' if р_реж == 'Г' else 'дефолт'),
                            gpu=р_реж == 'Г'))
    json.dump(итоги, open(os.path.join(ЗДЕСЬ, 'g2_пара2800.json'), 'w',
                          encoding='utf-8'), ensure_ascii=False, indent=1)
