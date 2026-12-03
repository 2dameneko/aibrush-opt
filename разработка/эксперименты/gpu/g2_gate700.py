# -*- coding: utf-8 -*-
"""G2/STOP-2: гейты 700 px для GPU-ветки.

    aibrush-venv\\python.exe -X utf8 out\\_g2_gpu\\g2_gate700.py          (из разработки)

Порядок:
  1. дефолт (KIST_GPU=0): рецепт 700 (сид 5, этапы 1234, --fast) → md5 = золото 5d5a6e4d…
  2. GPU (KIST_GPU=1): тот же рецепт → рисуется, md5 свой;
  3. метрики лист_метрики.py по обоим листам (SSIM/|Δ| к источнику);
  4. парные кропы 1:1 лицо/тень (формат СРАВНИ_КРОПЫ) в out\\_g2_gpu\\кропы\\;
  5. парные wall: чередование дефолт/GPU ×2 (шум ±10 % — только пары).
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
РАЗР = os.path.abspath(os.path.join(ЗДЕСЬ, '..', '..'))
PY = r'C:\Users\lekhin\AppData\Local\Temp\opencode\aibrush-venv\Scripts\python.exe'
SRC = os.path.join('out', 'source',
                   '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')
ЗОЛОТО = '5d5a6e4d16b55d4b3a2819963286b4ba'
КРОПЫ = {'лицо': (270, 195, 445, 370), 'тень': (15, 237, 190, 412)}   # /4 от полей 2800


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
              errors='replace') as log:
        т0 = time.perf_counter()
        р = subprocess.run([PY, '-X', 'utf8', 'paint_copy2.py', '--src', SRC,
                            '--out', out, '--side', '700', '--seed', '5',
                            '--stages', '1234', '--fast'],
                           cwd=РАЗР, stdout=log, stderr=subprocess.STDOUT, env=env)
        wall = time.perf_counter() - т0
    рез = dict(имя=имя, gpu=gpu, wall=round(wall, 1), rc=р.returncode)
    if р.returncode == 0:
        рез['md5copy'] = md5ф(os.path.join(РАЗР, out, 'copy.png'))
    print(рез, flush=True)
    return рез


def метрики():
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    р = subprocess.run([PY, '-X', 'utf8', 'лист_метрики.py',
                        os.path.join('out', '_g2_gpu', 'лист_700_дефолт'),
                        os.path.join('out', '_g2_gpu', 'лист_700_gpu')],
                       cwd=РАЗР, env=env, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    print(р.stdout)
    return р.stdout


def кропы():
    from PIL import Image
    кат = os.path.join(ЗДЕСЬ, 'кропы')
    os.makedirs(кат, exist_ok=True)
    строки = []
    for реж, имя in (('def', 'лист_700_дефолт'), ('gpu', 'лист_700_gpu')):
        im = Image.open(os.path.join(РАЗР, 'out', '_g2_gpu', имя, 'copy.png')).convert('RGB')
        for ким, box in КРОПЫ.items():
            ур = os.path.join(кат, 'п700_%s_%s.png' % (реж, ким))
            im.crop(box).save(ур)
            строки.append(ур)
    # сшитые пары рядом для «глазами»
    for ким in КРОПЫ:
        a = Image.open(os.path.join(кат, 'п700_def_%s.png' % ким))
        b = Image.open(os.path.join(кат, 'п700_gpu_%s.png' % ким))
        п = Image.new('RGB', (a.width * 2 + 8, a.height), (255, 255, 255))
        п.paste(a, (0, 0))
        п.paste(b, (a.width + 8, 0))
        п.save(os.path.join(кат, 'п700_рядом_%s.png' % ким))
        строки.append(os.path.join(кат, 'п700_рядом_%s.png' % ким))
    print('\n'.join(строки))
    return строки


def main():
    итоги = {'пара_1': [], 'пара_2': []}
    print('== гейт 1: дефолт, золото ==', flush=True)
    д = прогон('лист_700_дефолт', gpu=False)
    золото = д.get('md5copy') == ЗОЛОТО
    print('золото:', 'ДА' if золото else 'НЕТ (%s)' % д.get('md5copy'), flush=True)
    print('== гейт 2: GPU ==', flush=True)
    г = прогон('лист_700_gpu', gpu=True)
    print('== метрики ==', flush=True)
    м = метрики()
    open(os.path.join(ЗДЕСЬ, 'g2_метрики_700.txt'), 'w', encoding='utf-8').write(м)
    print('== кропы ==', flush=True)
    кропы()
    print('== парные wall (дефолт, GPU) ×2 ==', flush=True)
    for н in ('пара_1', 'пара_2'):
        итоги[н] = [прогон('лист_700_дефолт', gpu=False), прогон('лист_700_gpu', gpu=True)]
    json.dump(dict(золото=золото, дефолт=д, gpu=г, пары=итоги),
              open(os.path.join(ЗДЕСЬ, 'g2_гейты700.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('готово; золото:', золото)


if __name__ == '__main__':
    main()
