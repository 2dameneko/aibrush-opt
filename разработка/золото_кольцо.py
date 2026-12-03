# -*- coding: utf-8 -*-
"""Пересъёмка золотых md5 после включения «светлого кольца» (порог 0.8 по умолчанию).

Команды собирает `схема.команда` — ровно те, что строит очередь приложения, поэтому
тест проверяет ту же командную строку, что дала эталон. Печатает md5 copy.png,
copy_flat.png и copy.jsonl: гейты просят все три.
"""
import hashlib
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import config                      # noqa: E402
import схема                       # noqa: E402

ИСТОЧНИК = os.path.join(config.РАЗРАБОТКА, 'out', 'source',
                        '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')


def md5(путь):
    with open(путь, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def прогнать(имя, парам, доп=None):
    каталог = os.path.join(config.РАЗРАБОТКА, 'out', '_золото_кольцо', имя)
    argv = [config.RENDER_PY, '-X', 'utf8'] + схема.команда(парам, ИСТОЧНИК, каталог)
    т = time.time()
    r = subprocess.run(argv, cwd=config.РАЗРАБОТКА, env=config.окружение_рендера(доп),
                       stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, timeout=1800)
    if r.returncode:
        print('%-14s УПАЛ код %d' % (имя, r.returncode))
        return
    лист = md5(os.path.join(каталог, 'copy.png'))
    плоск = os.path.join(каталог, 'copy_flat.png')
    журн = os.path.join(каталог, 'copy.jsonl')
    print('%-14s %5.0f с · copy %s · flat %s · журнал %s'
          % (имя, time.time() - т, лист[:8],
             md5(плоск)[:8] if os.path.exists(плоск) else 'нет',
             md5(журн)[:8] if os.path.exists(журн) else 'нет'))
    print('   Полное copy.png: %s' % лист)
    if os.path.exists(плоск):
        print('   Полное flat   : %s' % md5(плоск))
    if os.path.exists(журн):
        print('   Полное журнал : %s' % md5(журн))


os.makedirs(os.path.join(config.РАЗРАБОТКА, 'out', '_золото_кольцо'), exist_ok=True)
print('источник:', os.path.basename(ИСТОЧНИК), os.path.exists(ИСТОЧНИК))
прогнать('G0_700', dict(side=700, seed=5, stages='1234', fast=True, полосы=1, обзор=True))
прогнать('G0_700_f32', dict(side=700, seed=5, stages='1234', fast=True, полосы=1, обзор=False,
                            приближение='f32'), {'KIST_ПРИБЛ': 'f32'})
прогнать('G0_700_вектор', dict(side=700, seed=5, stages='1234', fast=True, полосы=1,
                               обзор=False, поставщик='вектор'))
прогнать('G0_700_выкл', dict(side=700, seed=5, stages='1234', fast=True, полосы=1, обзор=False,
                             кольцо=0.0))
прогнать('G1_1400', dict(side=1400, seed=5, stages='1234', fast=True, полосы=1, обзор=False))
