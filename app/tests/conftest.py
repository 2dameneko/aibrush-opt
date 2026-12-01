# -*- coding: utf-8 -*-
"""Тестовый стенд: сервер на своём каталоге данных и с заглушкой рендера.

Переменные окружения ставятся ДО импорта config/server: тот читает их при импорте.
"""
import os
import pathlib
import sys
import tempfile

ЗДЕСЬ = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ЗДЕСЬ.parent))

os.environ['AIBRUSH_FAKE_RENDER'] = '1'
os.environ['AIBRUSH_DATA'] = tempfile.mkdtemp(prefix='kistyu-test-')
os.environ['STUB_PAINT'] = str(ЗДЕСЬ / 'stub_paint.py')
os.environ.setdefault('STUB_SECS', '0.05')

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope='session')
def клиент():
    import server
    with TestClient(server.app) as к:
        yield к


@pytest.fixture(scope='session')
def источник(клиент):
    """Маленькая картинка на диске → POST /sources путём."""
    from PIL import Image
    путь = os.path.join(os.environ['AIBRUSH_DATA'], 'проба.png')
    им = Image.new('RGB', (120, 80))
    for x in range(120):
        for y in range(80):
            им.putpixel((x, y), (x * 2 % 256, y * 3 % 256, 128))
    им.save(путь)
    о = клиент.post('/sources', json={'путь': путь})
    assert о.status_code == 200, о.text
    return о.json()
