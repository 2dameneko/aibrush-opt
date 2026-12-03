# -*- coding: utf-8 -*-
"""Парная wall-сверка ЛЮБОГО флага среды на эталонных рецептах (инструмент координатора).

    python -X utf8 ab_флаг_wall.py sheet draft --среда KIST_SPLAT_RUN=1

Рецепты те же, что в `ab_r2_wall.py` (и те же эталонные md5): `sheet` — 1400 px без пула,
`draft` — канонный черновик 2800 px (пул 8 + spawn + пакетный поставщик), `finish` —
финишные полосы 2800 px. Порядок чередуем (дефолт, флаг, дефолт, флаг), сравнение — по
минимумам пары; лист обязан остаться эталонным, иначе мера не «быстрее», а «другая».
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
    'sheet': dict(скр='paint_copy2.py',
                  арг=['--side', '1400', '--seed', '5', '--stages', '1234', '--fast',
                       '--без-обзора'],
                  эталон='ebc9bb5a', потолок=300),      # 04.12, кольцо 0.8 (до правила adbc5ff8)
    'draft': dict(скр='paint_copy2.py',
                  арг=['--side', '2800', '--seed', '5', '--stages', '1234', '--fast',
                       '--без-обзора', '--кисть', '0.85', '--плотность', '2.0',
                       '--cores', '8', '--пул-кистей', '8',
                       '--порядок', 'полосы', '--поставщик', 'вектор'],
                  эталон='abb99c04', потолок=900, spawn=True),   # то же: ДО правила, переснять
    'finish': dict(скр='paint_bands.py',
                   арг=['--side', '2800', '--seed', '11', '--stages', '1234', '--fast',
                        '--полосы', '14', '--ось', 'x', '--гало', '160', '--кисть', '0.85',
                        '--плотность', '2.0'],
                   эталон='36e4fde5', потолок=700),     # лист ДО правила: под кольцом 0.8 он другой
}


def прогон(рецепт, среда, флагом, повтор):
    р = РЕЦЕПТЫ[рецепт]
    метка = ''.join(c for c in '|'.join(среда) if c.isalnum()) or 'flag'
    имя = '%s_%s%s' % (рецепт, метка if флагом else 'def', повтор)
    out = os.path.join('out', '_coord', 'f_' + имя)
    env = dict(os.environ, PYTHONPATH=r'..\движок;windll_patch', PYTHONIOENCODING='utf-8')
    for к in ('KIST_ПРИБЛ', 'KIST_ПРИБЛ_МИНУС', 'KIST_GPU', 'KIST_ROVNO', 'KISTBOX_DLL',
              'KIST_RUN', 'KIST_RUN_ЯДРО', 'KIST_SPLAT_RUN', 'KIST_BATCH'):
        env.pop(к, None)
    env['KIST_SPAWN'] = '1' if р.get('spawn') else '0'
    if флагом:
        for стр in среда:
            к, в = стр.split('=', 1)
            env[к] = в
    cmd = [PY, '-X', 'utf8', р['скр'], '--src', SRC] + р['арг'] + ['--out', out]
    лог = os.path.join(АРТ, 'flagwall_%s.log' % имя)
    т0 = time.perf_counter()
    with open(лог, 'w', encoding='utf-8', errors='replace') as ф:
        p = subprocess.run(cmd, cwd=РАЗ, stdout=ф, stderr=subprocess.STDOUT, env=env,
                           timeout=р['потолок'])
    wall = time.perf_counter() - т0
    п = os.path.join(РАЗ, out, 'copy.png')
    md5 = hashlib.md5(open(п, 'rb').read()).hexdigest() if os.path.exists(п) else ''
    print('%-24s wall=%6.1f rc=%d copy=%s%s' % (имя, wall, p.returncode, md5[:8],
          '' if md5.startswith(р['эталон']) else '  ≠ ЭТАЛОН %s' % р['эталон']), flush=True)
    return dict(имя=имя, wall=round(wall, 1), rc=p.returncode, md5=md5,
                эталон_ок=md5.startswith(р['эталон']))


if __name__ == '__main__':
    арг, і, среда = [], 1, []
    while і < len(sys.argv):
        if sys.argv[і] == '--среда':
            і += 1
            while і < len(sys.argv) and not sys.argv[і].startswith('--'):
                среда.append(sys.argv[і])
                і += 1
            continue
        арг.append(sys.argv[і])
        і += 1
    assert среда, 'нужно --среда К=З'
    наборы = арг or ['sheet', 'draft']
    рез = []
    for рецепт in наборы:
        for повтор in ('', 'б'):
            for флагом in (False, True):
                рез.append(прогон(рецепт, среда, флагом, повтор))
        а = [р['wall'] for р in рез if р['имя'].startswith(рецепт + '_def')]
        б = [р['wall'] for р in рез if р['имя'].startswith(рецепт + '_' +
             ''.join(c for c in '|'.join(среда) if c.isalnum()))]
        print('%-7s дефолт %s · %s %s → %+.1f %% (мин) · %+.1f %% (медиана) · листы %s'
              % (рецепт, а, ','.join(среда), б, 100.0 * (min(б) / min(а) - 1),
                 100.0 * (sorted(б)[len(б) // 2] / sorted(а)[len(а) // 2] - 1),
                 'побитово' if all(р['эталон_ок'] for р in рез if р['имя'].startswith(рецепт))
                 else 'РАЗНЫЕ'))
    with open(os.path.join(АРТ, 'flagwall.json'), 'w', encoding='utf-8') as ф:
        json.dump(рез, ф, ensure_ascii=False, indent=1)
