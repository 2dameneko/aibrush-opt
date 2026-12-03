# -*- coding: utf-8 -*-
"""ab_гало.py — веер гало при фиксированной ширине перелива: сколько перекрытия реально нужно.

Зачем отдельный инструмент. У `paint_bands.py` гало и ширина кросс-фейда — одна переменная
(`переход` по умолчанию = `гало`). Если просто снизить `--гало`, лист поедет на всех стыках
из-за более узкого перелива, и мы не узнаем, хватило ли ПОКРАСКИ. Поэтому:

  * опыт A: `--переход` прибит (48), меняется только гало. База — (гало 160, переход 48).
    Если md5(160,48) == md5(H,48), значит при гало H сшивка видит тот же холст у стыка,
    то есть запаса истории хватает. Минимум такого H — ответ на «до какого предела можно».
  * контроль: (гало 160, переход 160) обязан дать золотой md5 рецепта — проверка стенда.

    python -X utf8 ab_гало.py --полосы 14 --side 2800 --seed 11
    python -X utf8 ab_гало.py --гало 120 96 80 72 64 --переход 48

Пишет в out/_coord: h_<гало>_<переход>/copy.png и halo_<гало>_<переход>.log; строку за прогон
печатает сразу (wall, md5, усилитель работы из stdout paint_bands).
"""
import argparse
import hashlib
import os
import re
import subprocess
import sys
import time

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
АРТ = os.path.join(ЗДЕСЬ, 'out', '_coord')
PY = r'C:\Users\lekhin\AppData\Local\Temp\opencode\aibrush-venv\Scripts\python.exe'
SRC = os.path.join('out', 'source',
                   '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')
ЗОЛОТО = '36e4fde5'


def прогон(гало, переход, а):
    метка = 'h_%d_%d' % (гало, переход)
    out = os.path.join('out', '_coord', метка)
    env = dict(os.environ, PYTHONPATH=r'..\движок;windll_patch', PYTHONIOENCODING='utf-8')
    for к in ('KIST_ПРИБЛ', 'KIST_ПРИБЛ_МИНУС', 'KIST_GPU', 'KIST_ROVNO', 'KISTBOX_DLL',
              'KIST_RUN', 'KIST_RUN_ЯДРО', 'KIST_SPLAT_RUN', 'KIST_BATCH'):
        env.pop(к, None)
    env['KIST_SPAWN'] = '0'
    cmd = [PY, '-X', 'utf8', 'paint_bands.py', '--src', SRC,
           '--side', str(а.side), '--seed', str(а.seed), '--stages', '1234', '--fast',
           '--полосы', str(а.полосы), '--ось', 'x', '--гало', str(гало),
           '--переход', str(переход), '--кисть', '0.85', '--плотность', '2.0',
           '--out', out]
    лог = os.path.join(АРТ, 'halo_%s.log' % метка)
    т0 = time.perf_counter()
    with open(лог, 'w', encoding='utf-8', errors='replace') as ф:
        p = subprocess.run(cmd, cwd=ЗДЕСЬ, stdout=ф, stderr=subprocess.STDOUT, env=env,
                           timeout=а.потолок)
    wall = time.perf_counter() - т0
    п = os.path.join(ЗДЕСЬ, out, 'copy.png')
    md5 = hashlib.md5(open(п, 'rb').read()).hexdigest() if os.path.exists(п) else ''
    текст = open(лог, encoding='utf-8', errors='replace').read()
    м = re.search(r'лишней работы ×([\d.,]+)', текст)
    усилитель = м.group(1) if м else '?'
    print('гало %3d переход %3d: wall=%6.1f rc=%d copy=%s усилитель=×%s' % (
        гало, переход, wall, p.returncode, md5[:8], усилитель), flush=True)
    return dict(гало=гало, переход=переход, wall=round(wall, 1), md5=md5,
                усилитель=усилитель, rc=p.returncode, log=лог, out=out)


def разница(а_пнг, б_пнг):
    import numpy as np
    from PIL import Image
    A = np.asarray(Image.open(а_пнг).convert('RGB'), dtype=np.int16)
    B = np.asarray(Image.open(б_пнг).convert('RGB'), dtype=np.int16)
    if A.shape != B.shape:
        return 'размеры разные'
    d = np.abs(A - B).max(axis=2)
    return ('пикселей изменено %d из %d (%.4f %%) · макс Δ %d · Δ>2: %d · Δ>8: %d'
            % (int((d >= 1).sum()), d.size, 100.0 * (d >= 1).sum() / d.size,
               int(d.max()), int((d > 2).sum()), int((d > 8).sum())))


if __name__ == '__main__':
    а = argparse.ArgumentParser()
    а.add_argument('--гало', type=int, nargs='+', default=[120, 96, 80, 72, 64, 48])
    а.add_argument('--переход', type=int, default=48)
    а.add_argument('--полосы', type=int, default=14)
    а.add_argument('--side', type=int, default=2800)
    а.add_argument('--seed', type=int, default=11)
    а.add_argument('--потолок', type=int, default=900)
    а.add_argument('--контроль', action='store_true',
                   help='сначала (160,160): обязан воспроизвести золотой md5 рецепта')
    а.add_argument('--без-базы', action='store_true',
                   help='не гонять базу (160,переход), если её лист уже посчитан')
    о = а.parse_args()
    os.makedirs(АРТ, exist_ok=True)
    рез = []
    if о.контроль:
        рез.append(прогон(160, 160, о))
        assert рез[-1]['md5'].startswith(ЗОЛОТО), 'КОНТРОЛЬ НЕ ВОСПРОИЗВЁЛ ЗОЛОТО: ' + рез[-1]['md5']
        print('контроль (160,160) = золото %s — стенд исправен' % ЗОЛОТО, flush=True)
    база = None
    if not о.без_базы:
        база = прогон(160, о.переход, о)
        рез.append(база)
    for h in о.гало:
        if h == 160 and not о.без_базы:
            continue
        рез.append(прогон(h, о.переход, о))
    if база is None:
        база = dict(md5='', out='out/_coord/h_160_%d' % о.переход, гало=160,
                    переход=о.переход)
    print('\n=== веер (переход %d) ===' % о.переход)
    б = os.path.join(ЗДЕСЬ, база['out'], 'copy.png')
    for р in рез:
        if р['переход'] != о.переход:
            continue
        равен = 'ДА' if р['md5'] == база['md5'] else 'нет'
        print('гало %3d: wall %6.1f · copy %s · совпал с базой %s' % (
            р['гало'], р['wall'], р['md5'][:8], равен))
        if равен == 'нет' and os.path.exists(б):
            print('        ' + разница(os.path.join(ЗДЕСЬ, р['out'], 'copy.png'), б))