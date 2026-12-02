# -*- coding: utf-8 -*-
"""Golden-тест побитовости: лист, собранный приложением, = лист из командной строки.

Команда строится тем же `схема.команда`, которым пользуется очередь, и обязана дать
эталонные md5. Медленный: красит настоящим конвейером (700 px ≈ 20 с, 1400 px ≈ 63 с),
запускать `pytest -m slow`.
"""
import hashlib
import os
import subprocess

import pytest

import config
import схема

ИСТОЧНИК = '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png'
ЭТАЛОН = 'adbc5ff8f456f4cbea25d664efd84446'          # copy.png, 1400 px (ab_tail.py)
ЭТАЛОН_700 = '5d5a6e4d16b55d4b3a2819963286b4ba'      # copy.png, 700 px (гейты.py)
ЭТАЛОН_700_ЖУРН = 'cd4ca0d6de02145111eec1d815de70ff'      # copy.jsonl (он же продукт UI)
ЭТАЛОН_700_F32 = 'f2c1c91033db3e550a4e30e76c1ce5f7'       # copy.png при KIST_ПРИБЛ=f32


def _источник():
    путь = os.path.join(config.РАЗРАБОТКА, 'out', 'source',
                        '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')
    if not os.path.exists(путь):
        pytest.skip('нет тестового исходника: %s' % путь)
    if not os.path.exists(config.RENDER_PY):
        pytest.skip('нет интерпретатора рендера: %s' % config.RENDER_PY)
    return путь


def _прогнать(парам, каталог, доп=None):
    argv = [config.RENDER_PY, '-X', 'utf8'] + схема.команда(парам, _источник(), каталог)
    r = subprocess.run(argv, cwd=config.РАЗРАБОТКА, env=config.окружение_рендера(доп),
                       stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, timeout=1200)
    assert r.returncode == 0, 'конвейер упал, код %d' % r.returncode
    with open(os.path.join(каталог, 'copy.png'), 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


@pytest.mark.slow
def test_побитовость_лист_700(tmp_path):
    """Быстрый вариант: рецепт 700 px из `гейты.py` (seed 5, этапы 1234, --fast)."""
    парам = dict(side=700, seed=5, stages='1234', fast=True, полосы=1, обзор=True)
    assert _прогнать(парам, str(tmp_path)) == ЭТАЛОН_700


@pytest.mark.slow
def test_приближение_f32_детерминированно_и_журнал_не_плыт(tmp_path):
    """f32: свой стабильный md5 листа, но журнал остаётся золотым байт в байт.

    f32 меняет пиксели в последнем бите (худший пиксель 1/255, на 2800 — четыре
    одиночные точки), но не решения конвейера: порядок мазков, их координаты и тон
    в copy.jsonl те же. Поэтому журнал под f32 фиксирован тем же эталоном, что и f64,
    а лист — своим (regression-гейт на смену ядер или numpy).
    """
    парам = dict(side=700, seed=5, stages='1234', fast=True, полосы=1, обзор=False,
                 приближение='f32')
    assert _прогнать(парам, str(tmp_path), {'KIST_ПРИБЛ': 'f32'}) == ЭТАЛОН_700_F32
    with open(os.path.join(str(tmp_path), 'copy.jsonl'), 'rb') as f:
        assert hashlib.md5(f.read()).hexdigest() == ЭТАЛОН_700_ЖУРН


@pytest.mark.slow
def test_пакетный_поставщик_лист_побитово(tmp_path):
    """--поставщик=вектор обязан давать ровно золотой лист (он в черновых пресетах)."""
    парам = dict(side=700, seed=5, stages='1234', fast=True, полосы=1, обзор=False,
                 поставщик='вектор')
    assert _прогнать(парам, str(tmp_path)) == ЭТАЛОН_700


@pytest.mark.slow
def test_побитовость_лист_1400(tmp_path):
    """Тот же прогон, что `ab_tail.прогон`: md5 copy.png обязан быть эталонным."""
    парам = dict(side=1400, seed=5, stages='1234', fast=True, полосы=1, обзор=False)
    assert _прогнать(парам, str(tmp_path)) == ЭТАЛОН
