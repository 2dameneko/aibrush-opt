# -*- coding: utf-8 -*-
"""Сессия «с оператором» поверх АВТОМАСЛА out/oil1920: акценты, которые сделал бы художник.

Постдийно: s1_tma.py → кропы → s2_svet.py → кропы → s3_akcenty.py → итог.
Холст: первый этап проигрывает copy.jsonl (кисть.повтор — бит в бит) и сохраняет лист.npz;
дальние этапы грузят npz. Новые мазки — мокрым по сухому, отдельными слоями-акцентами.
Координаты — в сетке листа 1920×1440.
"""
import json
import os
import sys

import numpy as np
from PIL import Image

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
РАЗР = os.path.dirname(ЗДЕСЬ)
ДВИЖОК = os.path.join(os.path.dirname(РАЗР), 'движок')
sys.path.insert(0, РАЗР)
sys.path.insert(0, ДВИЖОК)
try:
    import native                                                  # горячий путь Rust (если собран)
    native.поставить()
except Exception as е:
    print('rust-путь не подключён:', е, flush=True)

from кисть import Холст, Кисть, жест                               # noqa: E402
from кисть.повтор import повторить                                 # noqa: E402

АВТО = os.path.join(РАЗР, 'out', 'oil1920')
ЖУРНАЛ = os.path.join(АВТО, 'copy.jsonl')
ЛИСТ = os.path.join(ЗДЕСЬ, 'лист.npz')
ИСХОД = os.path.join(РАЗР, 'out', 'source',
                     '__paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')
W, H = 1920, 1440
ПРЕСЕТ = lambda n: os.path.join(ДВИЖОК, 'пресеты', n + '.json')    # noqa: E731


def историчен(этап):
    """Защита от двойного прогона: метка этапа рядом с npz."""
    м = os.path.join(ЗДЕСЬ, этап + '.сделан')
    if os.path.exists(м):
        return True
    open(м, 'w').close()
    return False


def src():
    им = Image.open(ИСХОД).convert('RGB')
    if им.size != (W, H):
        им = им.resize((W, H), Image.LANCZOS)
    return np.asarray(им, np.float32) / 255.0


def сргб(a):
    return (np.clip(a, 0, 1) * 255.0).astype(np.uint8)


def холст():
    if os.path.exists(ЛИСТ):
        х = Холст.загрузить(ЛИСТ, ядра=1, подсказки=False)
        print('холст: загружен %s' % ЛИСТ, flush=True)
    else:
        х, n = повторить((s for s in open(ЖУРНАЛ, encoding='utf-8')),
                         ширина=W, высота=H, грунт=(214.0, 206.0, 193.0), ядра=1)
        print('холст: проигран журнал, %d мазков' % n, flush=True)
    return х


def кисть(имя, **подмена):
    return Кисть.из_файла(ПРЕСЕТ(имя), **подмена)


def положить(х, путь, цвет, к, rng, сид, нажим=0.6, слой='акцент', нагрузка=0.5, ровно=None,
             объект=None):
    """Один ход оператора: путь из опорных точек (сегменты — cubic-жёст)."""
    if путь is None or len(путь) < 2:
        return None
    т = жест(np.asarray(путь, float).tolist(), getattr(к, 'ширина', 30), 'остановка', rng,
             нажим=нажим)
    return х.мазок(т, цвет, к, слой=слой, сид=int(сид), нагрузка=нагрузка, ровно=ровно,
                   объект=объект, намерение='оператор ' + (объект or ''))


def крок(х, имя, область, масштаб=1.0):
    """Крок листа рядом с оригиналом (для вердикта оператора)."""
    s = src()
    x0, y0, x1, y1 = (int(v) for v in область)
    путь = os.path.join(ЗДЕСЬ, имя)
    х.взгляд(область, масштаб=масштаб, рядом=сргб(s[y0:y1, x0:x1]), путь=путь)
    print('крок → %s' % путь, flush=True)


def итог(х, имя='итог.png'):
    х.досчитать()
    х.png(os.path.join(ЗДЕСЬ, имя))
    х.сохранить(ЛИСТ)
    print('итог → %s · %s' % (os.path.join(ЗДЕСЬ, имя), ЛИСТ), flush=True)
