# -*- coding: utf-8 -*-
"""конверт_пресетами.py — одно фото через избранные пресеты командой самого приложения.

    python -X utf8 конверт_пресетами.py --src "D:\...\732\__paint___....png"
    python -X utf8 конверт_пресетами.py --src ... --пресеты b085_p20 b057_p28 b040_p40
    python -X utf8 конверт_пресетами.py --src ... --side 2800      # если нужно меньше

По умолчанию лист = СВОЁ разрешение фото (длинная сторона, потолок 6000 px), как в
приложении после 04.12: вход не ужимается без спроса. argv и среда собираются
`схема.команда`/`схема.окружение_джоба` — ровно то, что делает кнопка *Run*; чужие
KIST_*-переменные из окружения снимаются, чтобы лист был боевым, а не стендовым.

Пишет <out>/<пресет>/copy.png, copy_flat.png, журналы; и превью 1400 px в <out>/_превью.
"""
import argparse
import hashlib
import os
import subprocess
import sys
import time

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
КОРЕНЬ = os.path.dirname(ЗДЕСЬ)
sys.path.insert(0, os.path.join(КОРЕНЬ, 'app'))

import config                                                # noqa: E402
import схема                                                 # noqa: E402

ИЗБРАННЫЕ = ['b085_p20', 'b057_p28', 'b040_p40']
СНИМАТЬ = ('KIST_ПРИБЛ', 'KIST_ПРИБЛ_МИНУС', 'KIST_GPU', 'KIST_ROVNO', 'KIST_SPLAT_RUN',
           'KIST_BATCH', 'KIST_NATIVE', 'KIST_NATIVE_STRICT', 'KIST_SPAWN', 'KIST_BOX',
           'KIST_KS', 'KIST_А3', 'KIST_RUN', 'KIST_RUN_ЯДРО', 'KISTBOX_DLL', 'KIST_PROBE_MAPS')


def md5ф(путь):
    return hashlib.md5(open(путь, 'rb').read()).hexdigest() if os.path.exists(путь) else ''


def прогон(ключ, карточка, src, side, out, потолок):
    парам = dict(схема.по_умолчанию(), **{к: в for к, в in карточка.items()
                                          if к not in ('смысл', 'ssim_к_источнику',
                                                       'память_гб', 'время_с',
                                                       'канон_04_12', 'прогоны_04_12_с',
                                                       'канон_до_полос_04_12',
                                                       'время_до_оконного_сплота_с',
                                                       'прогоны_03_12_с')})
    if side:
        парам['side'] = int(side)
    каталог = os.path.join(out, ключ)
    os.makedirs(каталог, exist_ok=True)
    argv = схема.команда(парам, src, каталог)
    env = {к: в for к, в in config.окружение_рендера(схема.окружение_джоба(парам)).items()
           if к not in СНИМАТЬ}
    env.update(схема.окружение_джоба(парам))               # их не снимаем
    t0 = time.perf_counter()
    with open(os.path.join(каталог, 'лог.txt'), 'w', encoding='utf-8', errors='replace') as ф:
        p = subprocess.run([config.RENDER_PY, '-X', 'utf8'] + argv, cwd=ЗДЕСЬ,
                           stdout=ф, stderr=subprocess.STDOUT, env=env, timeout=потолок)
    wall = time.perf_counter() - t0
    копия = md5ф(os.path.join(каталог, 'copy.png'))
    плоск = md5ф(os.path.join(каталог, 'copy_flat.png'))
    print('%-12s лист %d px · wall=%6.1f с rc=%d copy=%s flat=%s → %s' % (
        ключ, парам['side'], wall, p.returncode, копия[:8], плоск[:8], каталог), flush=True)
    return dict(ключ=ключ, wall=round(wall, 1), rc=p.returncode, copy=копия, flat=плоск,
                каталог=каталог, side=парам['side'])


def main():
    а = argparse.ArgumentParser()
    а.add_argument('--src', required=True)
    а.add_argument('--пресеты', nargs='+', default=ИЗБРАННЫЕ)
    а.add_argument('--side', type=int, default=0, help='0 = собственное разрешение фото')
    а.add_argument('--out', default=os.path.join('out', '_пресеты'))
    о = а.parse_args()
    src = os.path.abspath(о.src)
    if not os.path.isfile(src):
        sys.exit('нет файла: ' + src)
    from PIL import Image
    ш, в = Image.open(src).size
    side = о.side or min(6000, max(ш, в))
    print('фото %dx%d → лист %d px · пресеты: %s' % (ш, в, side, ', '.join(о.пресеты)), flush=True)

    пр = схема.пресеты()
    рез = []
    for ключ in о.пресеты:
        if ключ not in пр:
            sys.exit('нет пресета %r; есть: %s' % (ключ, ', '.join(пр)))
        оценка = схема.оценка_листа(dict(схема.по_умолчанию(), **пр[ключ], side=side))
        print('  %s: оценка %d с' % (ключ, оценка), flush=True)
        рез.append(прогон(ключ, пр[ключ], src, side, о.out, int(3 * оценка + 60)))

    прев = os.path.join(о.out, '_превью')
    os.makedirs(прев, exist_ok=True)
    for р in рез:
        к = os.path.join(р['каталог'], 'copy.png')
        if not os.path.exists(к):
            continue
        im = Image.open(к).convert('RGB')
        if im.width > 1400:
            im = im.resize((1400, max(1, int(round(im.height * 1400.0 / im.width)))),
                           Image.LANCZOS)
        im.save(os.path.join(прев, р['ключ'] + '.png'))

    print('\n=== итог (лист %d px) ===' % side)
    for р in рез:
        print('%-12s %6.1f с · copy %s · flat %s' % (р['ключ'], р['wall'], р['copy'][:8],
                                                     р['flat'][:8]))
    print('файлы: %s · превью: %s' % (os.path.abspath(о.out), os.path.abspath(прев)))


if __name__ == '__main__':
    main()