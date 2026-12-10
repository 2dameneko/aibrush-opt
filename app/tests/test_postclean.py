# -*- coding: utf-8 -*-
"""Побитовость медианы яркости и обоих проходов постчистки."""
import ctypes
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock

import numpy as np
import pytest
from PIL import Image
from scipy import ndimage as nd

import config

sys.path.insert(0, config.ДВИЖОК)
import чистка_крапин as чистка                                             # noqa: E402


def _биты(ответ, эталон):
    assert (ответ.shape, ответ.dtype) == (эталон.shape, эталон.dtype)
    assert ответ.tobytes() == эталон.tobytes()


@pytest.fixture
def вызовы_ядра(monkeypatch):
    for флаг in ('KIST_NATIVE', 'KIST_CLEAN_MEDIAN'):
        monkeypatch.delenv(флаг, raising=False)
    путь = чистка._путь_к_ядру()
    try:
        библиотека = ctypes.CDLL(путь)
    except OSError:
        if Path(путь).exists():
            raise
        pytest.skip('kistbox не собран: ' + путь)
    if not hasattr(библиотека, 'median9_nearest_u16'):
        pytest.skip('kistbox без median9_nearest_u16: ' + путь)
    загрузить = чистка._ядро_медианы
    assert callable(загрузить())
    вызовы = []

    def считая():
        f = загрузить()
        if f is None:
            return None

        def вызвать(вход, выход, h, w):
            вызовы.append((h, w))
            f(вход, выход, h, w)

        return вызвать

    monkeypatch.setattr(чистка, '_ядро_медианы', считая)
    return вызовы


@pytest.mark.parametrize('форма', [(1, 1), (1, 17), (15, 1), (6, 8), (9, 9), (13, 21), (33, 7)])
def test_медиана_ядром_побитово(форма, вызовы_ядра):
    g = np.random.default_rng(7)
    rgb = g.integers(0, 256, (*форма, 3), dtype=np.uint8)
    край = np.zeros_like(rgb)
    край[:, край.shape[1] // 2:] = (255, 255, 254)
    for узор in (rgb, край, np.zeros_like(rgb), np.full_like(rgb, 255)):
        for a in (узор, np.asfortranarray(узор), узор.transpose(1, 0, 2)):
            л = a.astype(np.float32).mean(2)
            _биты(чистка._медиана_яркости(a, л, 9), nd.median_filter(л, size=9, mode='nearest'))
    assert len(вызовы_ядра) == 12


def _сверить_scipy(a, окно, monkeypatch):
    л = a.astype(np.float32).mean(2)
    эталон = nd.median_filter(л, size=окно, mode='nearest')
    spy = Mock(wraps=nd.median_filter)
    monkeypatch.setattr(nd, 'median_filter', spy)
    _биты(чистка._медиана_яркости(a, л, окно), эталон)
    assert spy.call_count == 1


@pytest.mark.parametrize('причина', ['KIST_NATIVE', 'KIST_CLEAN_MEDIAN', 'нет', 'старое'])
def test_медиана_без_ядра(причина, tmp_path, monkeypatch):
    for флаг in ('KIST_NATIVE', 'KIST_CLEAN_MEDIAN'):
        monkeypatch.delenv(флаг, raising=False)
    monkeypatch.setenv('KISTBOX_DLL', str(tmp_path / 'kistbox.dll'))
    if причина == 'старое':
        monkeypatch.setattr(ctypes, 'CDLL', lambda путь: object())
    elif причина != 'нет':
        monkeypatch.setenv(причина, '0')
        monkeypatch.setattr(ctypes, 'CDLL', lambda путь: pytest.fail('ядра отключены'))
    assert чистка._ядро_медианы() is None
    a = np.random.default_rng(8).integers(0, 256, (13, 21, 3), dtype=np.uint8)
    _сверить_scipy(a, 9, monkeypatch)


@pytest.mark.parametrize(('форма', 'тип', 'окно'), [
    ((13, 21, 3), 'uint8', 5), ((13, 21, 3), 'float64', 9), ((13, 21, 3), 'uint16', 9),
    ((13, 21, 4), 'uint8', 9), ((13, 21, 1), 'uint8', 9), ((0, 21, 3), 'uint8', 9),
])
def test_медиана_вне_контракта(форма, тип, окно, monkeypatch):
    monkeypatch.setattr(чистка, '_ядро_медианы', lambda: pytest.fail('этот вход не для ядра'))
    a = np.random.default_rng(9).integers(0, 256, форма, dtype=np.uint8).astype(тип)
    _сверить_scipy(a, окно, monkeypatch)


def _листок():
    g = np.random.default_rng(77)
    a = np.empty((240, 320, 3), np.uint8)
    a[:] = (205, 195, 180)
    a[:, 260:] = 40
    a[100:110, 260:268] = 230
    for _ in range(25):
        y, x = g.integers(2, (238, 318))
        r = g.integers(0, 3)
        a[y-r:y+r+1, x-r:x+r+1] = 120
    for _ in range(8):
        y, x = g.integers(4, (232, 200))
        ширина, высота = g.integers((22, 5), (26, 7))
        a[y:y+высота, x:x+ширина] = 110
    a[105, 262:266] = 90
    a[:2, :3] = 100
    return a


def _почистить_пару(каталог, a, monkeypatch):
    каталог.mkdir()
    плоский, с_фактурой = (каталог / имя for имя in ('copy_flat.png', 'copy.png'))
    Image.fromarray(a).save(плоский)
    Image.fromarray(np.minimum(a, 240) + np.uint8(15)).save(с_фактурой)
    журнал = []
    детектор = чистка.детектор

    def записать(кадр, **kw):
        м, б = детектор(кадр, **kw)
        журнал.append((кадр.tobytes(), м.tobytes(), int(м.sum()), б))
        return м, б

    with monkeypatch.context() as patch:
        patch.setattr(чистка, 'детектор', записать)
        блобов, пикселей, _ = чистка.чистить_файлы(плоский, с_фактурой, порог=0.7)
    assert len(журнал) == 2 and all(б for _, _, _, б in журнал)
    assert журнал[0][0] != журнал[1][0]                    # кольцо видит результат прохода A
    assert блобов == sum(з[3] for з in журнал)
    assert пикселей == sum(з[2] for з in журнал)
    with Image.open(плоский) as im:
        выход = np.asarray(im)
    assert (выход[:2, :3] != a[:2, :3]).all()
    _биты(выход[105, 262:266], a[105, 262:266])            # прицеп к тёмной графике
    return журнал, плоский.read_bytes(), с_фактурой.read_bytes()


def test_чистка_оба_прохода_без_ядер(tmp_path, monkeypatch):
    monkeypatch.setenv('KIST_CLEAN_MEDIAN', '0')
    _почистить_пару(tmp_path / 'scipy', _листок(), monkeypatch)


def test_чистка_ядром_и_scipy_побитово(tmp_path, monkeypatch, вызовы_ядра):
    a = _листок()
    monkeypatch.setenv('KIST_CLEAN_MEDIAN', '0')
    эталон = _почистить_пару(tmp_path / 'scipy', a, monkeypatch)
    assert not вызовы_ядра
    monkeypatch.delenv('KIST_CLEAN_MEDIAN')
    assert _почистить_пару(tmp_path / 'rust', a, monkeypatch) == эталон
    assert вызовы_ядра == [a.shape[:2], a.shape[:2]]


@pytest.mark.parametrize('каталог', [False, True])
def test_cli_чистки_с_параметрами(tmp_path, каталог):
    a = _листок()
    src, out = tmp_path / 'copy_flat.png', tmp_path / 'clean.png'
    Image.fromarray(a).save(src)
    арг = ['--in', str(tmp_path)] if каталог else ['--src', str(src), '--out', str(out)]
    script = Path(config.ДВИЖОК) / 'чистка_крапин.py'
    p = subprocess.run([sys.executable, '-X', 'utf8', str(script), '--порог', '0.7', '--окно', '5', *арг],
                       capture_output=True, encoding='utf-8', timeout=30)
    assert p.returncode == 0, p.stdout + p.stderr
    эталон, _, _ = чистка.почистить(a, поправка={'окно': 5, 'порог': 0.7})
    assert not np.array_equal(a, эталон)
    with Image.open(src if каталог else out) as im:
        _биты(np.asarray(im), эталон)
