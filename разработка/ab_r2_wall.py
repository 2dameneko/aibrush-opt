# -*- coding: utf-8 -*-
"""Координаторский wall-замер R2: хвост мазка в Rust против python-хвоста.

Снимает ПАРНЫМ ЧЕРЕДОВАНИЕМ (лист→флаг→лист→флаг) на двух путях: финиш (полосы 2800)
и черновик (пул 8 + spawn, 2800). Замеры годны только на тихой машине: при чужих
прогонах разброс доходит до ±17 % (G5 дал 336 и 287 с на одном рецепте).

python -X utf8 ab_r2_wall.py [finish|sheet|draft]

Флаг: KIST_RUN=1 (развилка хвоста) + KIST_RUN_ЯДРО=1 (стадии считает kistbox).
"""
import hashlib
import json
import os
import subprocess
import sys
import time

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
РАЗ = ЗДЕСЬ                        # каталог `разработка` — рабочий каталог конвейера
АРТ = os.path.join(ЗДЕСЬ, 'out', '_coord')   # артефакты прогонов (вне индекса)

PY = r'C:\Users\lekhin\AppData\Local\Temp\opencode\aibrush-venv\Scripts\python.exe'
SRC = os.path.join('out', 'source',
                   '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')

РЕЦЕПТЫ = {
    # финишный канон (базис П8 36e4fde5), ~208 с в покое
    'finish': dict(скр='paint_bands.py',
                   арг=['--side', '2800', '--seed', '11', '--stages', '1234', '--fast',
                        '--полосы', '14', '--ось', 'x', '--гало', '160', '--кисть', '0.85',
                        '--плотность', '2.0'],
                   эталон='36e4fde5', потолок=700),     # лист ДО правила: под кольцом 0.8 он другой
    # черновик без пула (одним процессом) — охват развилкой 100 % (золото adbc5ff8), ~63 с
    'sheet': dict(скр='paint_copy2.py',
                  арг=['--side', '1400', '--seed', '5', '--stages', '1234', '--fast',
                       '--без-обзора'],
                  эталон='ebc9bb5a', потолок=300),      # 04.12, кольцо 0.8 (до правила adbc5ff8)
    # быстрый черновик (пул 8 + spawn + векторный поставщик), ~146 с в покое
    'draft': dict(скр='paint_copy2.py',
                  арг=['--side', '2800', '--seed', '5', '--stages', '1234', '--fast',
                       '--без-обзора', '--кисть', '0.85', '--плотность', '2.0',
                       '--cores', '8', '--пул-кистей', '8',
                       '--порядок', 'полосы', '--поставщик', 'вектор'],
                   эталон='abb99c04', потолок=900, spawn=True),   # то же: ДО правила, переснять
}


def прогон(рецепт, флагом, повтор):
    р = РЕЦЕПТЫ[рецепт]
    имя = '%s_%s%s' % (рецепт, 'run' if флагом else 'def', повтор)
    out = os.path.join('out', '_coord', 'w_' + имя)
    env = dict(os.environ, PYTHONPATH=r'..\движок;windll_patch', PYTHONIOENCODING='utf-8')
    for к in ('KIST_ПРИБЛ', 'KIST_ПРИБЛ_МИНУС', 'KIST_GPU', 'KIST_ROVNO', 'KISTBOX_DLL'):
        env.pop(к, None)
    env['KIST_SPAWN'] = '1' if р.get('spawn') else '0'
    if флагом:
        env['KIST_RUN'] = '1'
        env['KIST_RUN_ЯДРО'] = '1'
        env['KIST_R2_STATS'] = os.path.join('out', '_coord', 'stats_%s.txt' % имя)
    cmd = [PY, '-X', 'utf8', р['скр'], '--src', SRC] + р['арг'] + ['--out', out]
    лог = os.path.join(АРТ, 'wall_%s.log' % имя)
    т0 = time.perf_counter()
    with open(лог, 'w', encoding='utf-8', errors='replace') as ф:
        p = subprocess.run(cmd, cwd=РАЗ, stdout=ф, stderr=subprocess.STDOUT, env=env,
                           timeout=р['потолок'])
    wall = time.perf_counter() - т0
    п = os.path.join(РАЗ, out, 'copy.png')
    md5 = hashlib.md5(open(п, 'rb').read()).hexdigest() if os.path.exists(п) else ''
    print('%-18s wall=%6.1f rc=%d copy=%s%s' % (имя, wall, p.returncode, md5[:8],
          '' if md5.startswith(р['эталон']) else '  ≠ ЭТАЛОН %s' % р['эталон']), flush=True)
    return dict(имя=имя, флагом=bool(флагом), wall=round(wall, 1), rc=p.returncode, md5=md5)


if __name__ == '__main__':
    наборы = sys.argv[1:] or ['finish', 'draft']
    рез = []
    for рецепт in наборы:
        for повтор in ('', 'б'):
            for флагом in (False, True):
                рез.append(прогон(рецепт, флагом, повтор))
        а = [р['wall'] for р in рез if р['имя'].startswith(рецепт + '_def') and рецепт in р['имя']]
        b = [р['wall'] for р in рез if р['имя'].startswith(рецепт + '_run') and рецепт in р['имя']]
        print('%-7s дефолт %s · R2 %s → %+.1f %% (мин) · %+.1f %% (медиана)'
              % (рецепт, а, b, 100.0 * (min(b) / min(a) - 1),
                 100.0 * (sorted(b)[len(b) // 2] / sorted(a)[len(a) // 2] - 1)), flush=True)
    with open(os.path.join(АРТ, 'wall_r2.json'), 'w', encoding='utf-8') as ф:
        json.dump(рез, ф, ensure_ascii=False, indent=1)
