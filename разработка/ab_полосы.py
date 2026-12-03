# -*- coding: utf-8 -*-
"""ab_полосы.py — веер числа полос при фиксированном гало: время против дублирования.

Полос больше → лучше упаковка процессов, но каждая полоса тащит гало с двух сторон:
работа = 1 + 2·гало·N/ширина. Поэтому «оптимум» — это компромисс, и его надо мерить,
а не выводить. Каждый N даёт ДРУГОЙ лист (свои сиды полос) — это варианты рецепта,
поэтому md5 тут не сравнивается; сравниваются wall и SSIM к источнику.

    python -X utf8 ab_полосы.py --полосы 8 10 12 14 16 --гало 96 --side 2800
"""
import argparse
import hashlib
import os
import re
import subprocess
import time

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
АРТ = os.path.join(ЗДЕСЬ, 'out', '_coord')
PY = r'C:\Users\lekhin\AppData\Local\Temp\opencode\aibrush-venv\Scripts\python.exe'
SRC = os.path.join('out', 'source',
                   '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')


def прогон(полосы, гало, а):
    метка = 'n%d_g%d' % (полосы, гало)
    out = os.path.join('out', '_coord', метка)
    env = dict(os.environ, PYTHONPATH=r'..\движок;windll_patch', PYTHONIOENCODING='utf-8')
    for к in ('KIST_ПРИБЛ', 'KIST_ПРИБЛ_МИНУС', 'KIST_GPU', 'KIST_ROVNO', 'KISTBOX_DLL',
              'KIST_RUN', 'KIST_RUN_ЯДРО', 'KIST_SPLAT_RUN', 'KIST_BATCH', 'KIST_PROBE_MAPS'):
        env.pop(к, None)
    env['KIST_SPAWN'] = '0'
    cmd = [PY, '-X', 'utf8', 'paint_bands.py', '--src', SRC,
           '--side', str(а.side), '--seed', str(а.seed), '--stages', '1234', '--fast',
           '--полосы', str(полосы), '--ось', 'x', '--гало', str(гало),
           '--кисть', '0.85', '--плотность', '2.0', '--out', out]
    лог = os.path.join(АРТ, 'polosy_%s.log' % метка)
    т0 = time.perf_counter()
    with open(лог, 'w', encoding='utf-8', errors='replace') as ф:
        p = subprocess.run(cmd, cwd=ЗДЕСЬ, stdout=ф, stderr=subprocess.STDOUT, env=env,
                           timeout=а.потолок)
    wall = time.perf_counter() - т0
    п = os.path.join(ЗДЕСЬ, out, 'copy.png')
    md5 = hashlib.md5(open(п, 'rb').read()).hexdigest()[:8] if os.path.exists(п) else ''
    текст = open(лог, encoding='utf-8', errors='replace').read()
    м = re.search(r'лишней работы ×([\d.,]+)', текст)
    print('полос %2d: wall=%6.1f rc=%d copy=%s усилитель=×%s' % (
        полосы, wall, p.returncode, md5, м.group(1) if м else '?'), flush=True)
    return dict(полосы=полосы, wall=round(wall, 1), rc=p.returncode, md5=md5,
                out=out, усилитель=м.group(1) if м else '?')


if __name__ == '__main__':
    а = argparse.ArgumentParser()
    а.add_argument('--полосы', type=int, nargs='+', default=[8, 10, 12, 14, 16])
    а.add_argument('--гало', type=int, default=96)
    а.add_argument('--side', type=int, default=2800)
    а.add_argument('--seed', type=int, default=5)
    а.add_argument('--потолок', type=int, default=900)
    о = а.parse_args()
    os.makedirs(АРТ, exist_ok=True)
    рез = [прогон(n, о.гало, о) for n in о.полосы]
    print('\n=== веер полос (гало %d, side %d) ===' % (о.гало, о.side))
    база = min(р['wall'] for р in рез)
    for р in рез:
        print('полос %2d: %6.1f с · к лучшему %+5.1f %% · усилитель ×%s · %s' % (
            р['полосы'], р['wall'], 100.0 * (р['wall'] / база - 1.0), р['усилитель'], р['md5']))