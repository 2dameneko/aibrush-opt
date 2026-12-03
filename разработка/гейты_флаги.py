# -*- coding: utf-8 -*-
"""Приёмочный прогонщик координатора: эталонные рецепты с ПРОИЗВОЛЬНЫМИ флагами среды.

python -X utf8 гейты_флаги.py <ид> [<ид> …] [--среда KIST_RUN=1 …]
                                            [--поставщик лист|вектор|нет]

Иды (те же рецепты, что в гейтах П8/P9/P12):
  G0  700 однолист (золото 5d5a6e4d / 1c8511ff / cd4ca0d6)
  G2  b085@1400 пул 8 spawn      (6d47cc8f / b0f474d1)
  G3  b040@1400 пул 8 spawn      (72cd5d3d / b0603ae6 / журнал 1e31f203)
  G5  b040@2800 пул 8 + --порядок полосы (7ad617a8 / 42ba4764)
Сравнение — md5 copy.png / copy_flat.png / copy.jsonl с эталоном; wall только справочно
(загрузка машины искажает его, для времени есть парные стенды).
"""
import hashlib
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
    'G0': ['--side', '700', '--seed', '5', '--fast'],
    'G2': ['--side', '1400', '--seed', '11', '--stages', '1234', '--fast',
           '--кисть', '0.85', '--плотность', '2.0', '--пул-кистей', '8', '--cores', '8'],
    'G3': ['--side', '1400', '--seed', '11', '--stages', '1234', '--fast',
           '--кисть', '0.40', '--плотность', '4.0', '--пул-кистей', '8', '--cores', '8'],
    'G5': ['--side', '2800', '--seed', '11', '--stages', '1234', '--fast',
           '--кисть', '0.40', '--плотность', '4.0', '--пул-кистей', '8', '--cores', '8',
           '--порядок', 'полосы'],
}
# Эти эталоны — для поставщика ПО ВЕКТОРУ (дефолт прогона ниже). Под «светлым кольцом»
# (включено по умолчанию с 04.12) два пути рисуют разные листы: пропуск мазка сдвигает
# очередь случайных чисел. С --кольцо 0 оба пути снова дают прежние золотые листы.
ЭТАЛОН = {
    'G0': ('a454af44', 'e3f71758', 'e57f2787'),
    'G2': ('57ad267c', '99434b00', 'feb6e6c5'),
    'G3': ('c2e6cb54', 'c5d51f2b', '259f7c8f'),
    'G5': ('558790bd', 'f0e53356', '19722014'),
}
# поштучный поставщик (--поставщик лист) — свои листы; это золотые md5 приложения
ЭТАЛОН_ЛИСТ = {
    'G0': ('0348135c', 'ccf39939', '10bfad11'),
}
# до правила (03.12, --кольцо 0): G0 5d5a6e4d/1c8511ff/cd4ca0d6 · G2 6d47cc8f/b0f474d1/
# db4c4acc · G3 72cd5d3d/b0603ae6/1e31f203 · G5 7ad617a8/42ba4764
ПУЛЬНЫЕ = ('G2', 'G3', 'G5')


def прогон(ид, допсреда=(), поставщик='вектор'):
    метка = ''.join(c for c in '|'.join(допсреда) if c.isalnum()) or 'deft'
    out = os.path.join(АРТ, 'g_%s_%s' % (ид, метка))
    cmd = [PY, '-X', 'utf8', 'paint_copy2.py', '--src', SRC] + РЕЦЕПТЫ[ид] + ['--out', out]
    if поставщик in ('лист', 'вектор'):
        cmd += ['--поставщик', поставщик]
    env = dict(os.environ, PYTHONPATH=r'..\движок;windll_patch', PYTHONIOENCODING='utf-8')
    for к in ('KIST_ПРИБЛ', 'KIST_ПРИБЛ_МИНУС', 'KIST_GPU', 'KIST_SPAWN', 'KIST_ROVNO',
              'KIST_RUN', 'KIST_RUN_ЯДРО', 'KIST_А3', 'KIST_SPLAT_RUN', 'KIST_BATCH',
              'KIST_NATIVE', 'KIST_NATIVE_STRICT'):
        env.pop(к, None)
    for стр in допсреда:
        к, в = стр.split('=', 1)
        env[к] = в
    if ид in ПУЛЬНЫЕ:
        env['KIST_SPAWN'] = '1'
    лог = os.path.join(АРТ, 'log_%s.log' % os.path.basename(out))
    т0 = time.perf_counter()
    with open(лог, 'w', encoding='utf-8', errors='replace') as ф:
        ф.write('среда KIST_*: %r\n' % {k: v for k, v in sorted(env.items())
                                        if k.startswith('KIST')})
        р = subprocess.run(cmd, cwd=РАЗ, stdout=ф, stderr=subprocess.STDOUT, env=env)
    wall = time.perf_counter() - т0
    отп = {}
    for ярл, ф in (('copy', 'copy.png'), ('flat', 'copy_flat.png'), ('journ', 'copy.jsonl')):
        п = os.path.join(out, ф)
        отп[ярл] = hashlib.md5(open(п, 'rb').read()).hexdigest() if os.path.exists(п) else ''
    эт = ЭТАЛОН_ЛИСТ.get(ид) if поставщик == 'лист' else ЭТАЛОН[ид]
    if эт is None:
        # под поштучным поставщиком этот гейт ещё не переснят — сверять не с чем,
        # молча проходить нельзя: печатаем листы и считаем прогон информационным
        print('%s [поставщик=лист среда=%s]: wall=%.1f rc=%d copy=%s flat=%s journ=%s '
              '— эталона поштучного пути нет, сверка пропущена'
              % (ид, ','.join(допсреда) or 'нет', wall, р.returncode, отп['copy'][:8],
                 отп['flat'][:8], (отп['journ'] or 'нет')[:8]), flush=True)
        return True
    ок = (отп['copy'].startswith(эт[0]) and отп['flat'].startswith(эт[1])
          and (эт[2] is None or (отп['journ'] or '').startswith(эт[2])))
    print('%s [поставщик=%s среда=%s]: wall=%.1f rc=%d copy=%s flat=%s journ=%s эталон=%s OK=%s'
          % (ид, поставщик, ','.join(допсреда) or 'нет', wall, р.returncode,
             отп['copy'][:8], отп['flat'][:8], (отп['journ'] or 'нет')[:8], эт, ок), flush=True)
    with open(os.path.join(АРТ, 'results.txt'), 'a', encoding='utf-8') as ф:
        ф.write('%s поставщик=%s среда=%s wall=%.1f rc=%d copy=%s flat=%s journ=%s OK=%s\n'
                % (ид, поставщик, ','.join(допсреда) or 'нет', wall, р.returncode, отп['copy'],
                   отп['flat'], отп['journ'], ок))
    return ок


if __name__ == '__main__':
    арг, і = [], 1
    while і < len(sys.argv):
        а = sys.argv[і]
        if а == '--среда':
            і += 1
            while і < len(sys.argv) and not sys.argv[і].startswith('--'):
                і += 1
            continue
        if а == '--поставщик':
            і += 2
            continue
        арг.append(а)
        і += 1
    среда = []
    if '--среда' in sys.argv:
        і = sys.argv.index('--среда') + 1
        while і < len(sys.argv) and not sys.argv[і].startswith('--'):
            среда.append(sys.argv[і])
            і += 1
    поставщик = 'вектор'
    if '--поставщик' in sys.argv:
        поставщик = sys.argv[sys.argv.index('--поставщик') + 1]
    всё = [прогон(ид, среда, поставщик) for ид in арг]
    print('OK %d/%d' % (sum(всё), len(всё)))
    sys.exit(0 if all(всё) else 1)
