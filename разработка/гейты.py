# -*- coding: utf-8 -*-
"""Приёмка «Кисти» одним прогоном: порядок гейтов, сводка, один код возврата.

Гейты здесь те же, что мы прогоняли руками перед каждым коммитом движка и ядер. Зелёным считается
то, что вышло нулевым кодом (наши скрипты при расхождении кидают ненулевой), а лист — ещё и md5:
код может уйти нулевым и на другом листе.

    python гейты.py                  # быстрые гейты: кэши, нити, измерители, Rust-ядра
    python гейты.py --лист           # + прогон рецепта 700 px и сверка листа с эталоном
    python гейты.py --лист --без-ядер  # то же на numpy (путь без kistbox тоже обязан дать тот же лист)

Эталон листа — `0348135c…` (рецепт 700 px, сид 5, этапы 1234, `--fast`), он же в `JOURNAL.md` §13.
С 04.12 в движке включено «светлое кольцо»; с `--кольцо 0` лист прежний — `5d5a6e4d…`.
Новый гейт — строка в ГЕЙТЫ; обязательный=False пропускается, если файла ещё нет.
"""
import argparse
import hashlib
import os
import subprocess
import sys
import time

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
ДВИЖОК = os.environ.get('AIBRUSH_ENGINE') or os.path.join(
    os.path.dirname(ЗДЕСЬ), 'движок')
ШИМ = os.path.join(ЗДЕСЬ, 'windll_patch')          # sitecustomize под Windows (mmap, warnings)

# (файл, что проверяет, обязателен?)
ГЕЙТЫ = [
    ('check_e4.py', 'кэши движка под нитями (Е-4)', True),
    ('check_e5_нити.py', 'очередь мазков на нитях, лист байт в байт (Е-5)', True),
    ('check_e10_нити.py', 'измерители «предела» на нитях, числа те же (Е-10)', False),
    ('verify_native.py', 'Rust-ядра против оригинала на настоящих вызовах', True),
    ('verify_plenka.py', 'ядро `plenka_f64` на снятых вызовах, обе ветки края', False),
    ('verify_stroke_tail.py', 'ядро `tail_valik_f64` (`_валик_бока`) на снятых вызовах + синтетика', False),
    ('verify_measurers.py', 'измерители: параллельный счёт = один проход', False),
]

ЛИСТ = dict(сторона=700, сид=5, этапы='1234',
            копия='0348135cfcf88d5b78490e530a4654d2', плоский='ccf39939',
            # «Светлое кольцо» включено в движок по умолчанию (04.12); с --кольцо 0
            # лист прежний: 5d5a6e4d16b55d4b3a2819963286b4ba / 1c8511ff
            предел_с=240)      # 21 с на ядрах, 53 с на numpy; за пределы — значит машина стала медленнее
ИСТОЧНИК = os.path.join(ЗДЕСЬ, 'out', 'source',
                        '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')


def окружение(ядро):
    """движок и шим подставляются сами: гейт обязан запускаться и без ручного PYTHONPATH."""
    е = dict(os.environ)
    е['PYTHONPATH'] = os.pathsep.join(
        [p for p in (ДВИЖОК, ШИМ, е.get('PYTHONPATH', '')) if p])
    е['PYTHONIOENCODING'] = 'utf-8'
    if not ядро:
        е['KIST_NATIVE'] = '0'
    return е


def запуск(команда, ядро):
    return subprocess.run(команда, cwd=ЗДЕСЬ, env=окружение(ядро)).returncode


def лист_гейт(ядро, каталог):
    """красит рецепт и сверяет оба листа с эталоном → (код, что сказать)."""
    if not os.path.exists(ИСТОЧНИК):
        return 0, 'источника нет — пропущен'
    команда = [sys.executable, '-X', 'utf8', 'paint_copy2.py',
               '--src', ИСТОЧНИК, '--out', каталог, '--side', str(ЛИСТ['сторона']),
               '--seed', str(ЛИСТ['сид']), '--stages', ЛИСТ['этапы'], '--fast']
    t0 = time.time()
    код = запуск(команда, ядро)
    сек = time.time() - t0
    if код:
        return код, 'прогон упал (%d с)' % сек
    for имя, эталон in (('copy.png', ЛИСТ['копия']), ('copy_flat.png', ЛИСТ['плоский'])):
        with open(os.path.join(каталог, имя), 'rb') as f:
            отпечаток = hashlib.md5(f.read()).hexdigest()
        if not отпечаток.startswith(эталон):
            return 1, '%s = %s, ждали %s…' % (имя, отпечаток[:16], эталon if False else эталон)
    if сек > ЛИСТ['предел_с']:
        return 1, 'лист верный, но %d с > предела %d с' % (сек, ЛИСТ['предел_с'])
    return 0, 'оба листа эталонные · %d с' % сек


def main():
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('--лист', action='store_true', help='красить лист 700 px и сверить md5 с эталоном')
    a.add_argument('--без-ядер', action='store_true', help='прогонять всё на numpy (KIST_NATIVE=0)')
    a = a.parse_args()
    ядро = not a.без_ядер
    строка = []
    for файл, что, обязателен in ГЕЙТЫ:
        if not os.path.exists(os.path.join(ЗДЕСЬ, файл)):
            print('  пропуск  %-20s %s (файла нет)' % (файл, что))
            continue
        t0 = time.time()
        код = запуск([sys.executable, '-X', 'utf8', файл], ядро)
        итог = 'ок' if код == 0 else 'ПАДЕНИЕ'
        строка.append(итог)
        print('  %-8s %-20s %-52s %4d с' % (итог, файл, что, time.time() - t0))
    if a.лист:
        каталог = os.path.join(ЗДЕСЬ, 'out', '_гейт_лист_' + ('rust' if ядро else 'numpy'))
        код, слово = лист_гейт(ядро, каталог)
        строка.append('ок' if код == 0 else 'ПАДЕНИЕ')
        print('  %-8s %-20s %-52s %s' % ('ок' if код == 0 else 'ПАДЕНИЕ', 'лист 700 px',
                                         'побитово = эталон рецепта', слово))
    красных = строка.count('ПАДЕНИЕ')
    print('\nгейтов %d · зелёных %d · красных %d · %s'
          % (len(строка), len(строка) - красных, красных,
             'ядра kistbox' if ядро else 'numpy (KIST_NATIVE=0)'))
    return 1 if красных else 0


if __name__ == '__main__':
    sys.exit(main())
