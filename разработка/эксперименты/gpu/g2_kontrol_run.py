# -*- coding: utf-8 -*-
"""G2/STOP-1: контроль — честный полосный прогон 2800 b085_p20 БЕЗ трассировщика
(тот же рецепт П8 85П), md5+wall. Нужен, чтобы отделить влияние трассы от влияния
новой ветки кода на лист (у П8 был более старый срез дерева)."""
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


def md5ф(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for c in iter(lambda: f.read(1 << 20), b''):
            h.update(c)
    return h.hexdigest()


def прогон(имя):
    out = os.path.join('out', '_g2_gpu', имя)
    os.makedirs(os.path.join(РАЗР, out), exist_ok=True)
    аргс = ['paint_bands.py', '--src', SRC, '--side', '2800', '--seed', '11',
            '--stages', '1234', '--fast', '--полосы', '14', '--ось', 'x',
            '--гало', '160', '--кисть', '0.85', '--плотность', '2.0', '--out', out]
    env = dict(os.environ, PYTHONPATH=r'..\движок;windll_patch',
               PYTHONIOENCODING='utf-8')
    with open(os.path.join(ЗДЕСЬ, 'log_%s.txt' % имя), 'w', encoding='utf-8',
              errors='replace') as log:
        т0 = time.perf_counter()
        p = subprocess.Popen([PY, '-X', 'utf8'] + аргс, cwd=РАЗР,
                             stdout=log, stderr=subprocess.STDOUT, env=env)
        rc = p.wait()
        wall = time.perf_counter() - т0
    р = dict(имя=имя, wall=round(wall, 1), rc=rc,
             md5copy=md5ф(os.path.join(РАЗР, out, 'copy.png')),
             md5flat=md5ф(os.path.join(РАЗР, out, 'copy_flat.png')))
    print(р, flush=True)
    with open(os.path.join(ЗДЕСЬ, 'контроль_%s.json' % имя), 'w', encoding='utf-8') as f:
        json.dump(р, f, ensure_ascii=False)
    return р


if __name__ == '__main__':
    for имя in sys.argv[1:] or ['лист_2800_контроль']:
        прогон(имя)
