# -*- coding: utf-8 -*-
"""Замер ВРЕМЕНИ стадий тела мазка до/после правок ALGO (инструмент приёмки).

Monkey-patch таймеров ПОСЛЕ `native.поставить()` (патчится то, что реально стоит в модуле,
включая обвязки Rust-ядер); поведение не меняется. Один прогон рецепта 700 px, seed 5,
этапы 1234, `--fast --без-обзора`; сводка секунд/вызовов по стадиям в stdout + out/замер_<tag>.json.

    python -X utf8 замер_правок.py [tag]        # tag — метка среза (base, fix1, …)
"""
import argparse
import functools
import json
import os
import sys
import time

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
ДВИЖОК = os.path.join(os.path.dirname(ЗДЕСЬ), 'движок')
ШИМ = os.path.join(ЗДЕСЬ, 'windll_patch')
for p in (ЗДЕСЬ, ДВИЖОК, ШИМ):
    if p not in sys.path:
        sys.path.insert(0, p)

ИСТОЧНИК = os.path.join(ЗДЕСЬ, 'out', 'source',
                        '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')

T = {}          # имя -> [вызовов, секунд]


def wrap(мод, имя, ключ=None):
    ф = getattr(мод, имя, None)
    if ф is None or getattr(ф, 'замер', False):
        return
    ключ = ключ or имя

    @functools.wraps(ф)
    def об(*а, **к):
        т = time.perf_counter()
        try:
            return ф(*а, **к)
        finally:
            р = T.setdefault(ключ, [0, 0.0])
            р[0] += 1
            р[1] += time.perf_counter() - т

    об.замер = True
    setattr(мод, имя, об)


def wrap_метод(cls, имя, ключ=None):
    ф = cls.__dict__.get(имя)
    статично = isinstance(ф, staticmethod)
    if статично:
        ф = ф.__func__
    if ф is None or getattr(ф, 'замер', False):
        return
    ключ = ключ or '%s.%s' % (cls.__name__, имя)

    @functools.wraps(ф)
    def об(*а, **к):
        т = time.perf_counter()
        try:
            return ф(*а, **к)
        finally:
            р = T.setdefault(ключ, [0, 0.0])
            р[0] += 1
            р[1] += time.perf_counter() - т

    об.замер = True
    setattr(cls, имя, staticmethod(об) if статично else об)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('tag', nargs='?', default='base')
    ap.add_argument('--side', type=int, default=700)
    ap.add_argument('--полное', action='store_true', help='профилировать все функции модулей конвейера')
    a = ap.parse_args()

    import native
    native.поставить()
    from кисть import укладка, срастание

    for имя in ('_брызги2', '_брызги_разом', '_годные_отсчёты', '_рядом_с_плёнкой',
                '_склон_кромки', '_кромка', '_сырое_ниже', '_рельеф_плёнки', '_вмешать',
                '_несёт_сырость', '_разровнять', '_ровняет_сырое', '_сомкнуть',
                '_коробка', '_коробка_цвет', '_размыть', '_в_окне'):
        wrap(укладка, имя)
    if a.полное:
        # полный профиль: все функции модулей конвейера мазка
        import types as _t
        from кисть import мягкая, пряди
        for м in (укладка, срастание, мягкая, пряди):
            for имя, ф in list(vars(м).items()):
                if isinstance(ф, _t.FunctionType) and ф.__module__ == м.__name__ and not getattr(ф, 'замер', False):
                    wrap(м, имя, '%s.%s' % (м.__name__.split('.')[-1], имя))
    # `положить_мазок` импортирован в другие модули движка напрямую — патчить все ссылки на оригинал
    родная = укладка.положить_мазок
    wrap(укладка, 'положить_мазок')
    wrap_метод(срастание.Просвет, '__init__')
    wrap_метод(срастание.Просвет, 'открыть')
    wrap_метод(срастание.Просвет, 'в_растр')
    wrap_метод(срастание.Струи, '__init__')
    wrap_метод(срастание.Край, 'на_месте')

    import paint_copy2 as pc
    # `положить_мазок` импортирован в другие модули движка напрямую — патчить все ссылки на оригинал
    for имя_мод, мод in list(sys.modules.items()):
        if имя_мод.startswith('кисть') and getattr(мод, 'положить_мазок', None) is родная:
            setattr(мод, 'положить_мазок', укладка.положить_мазок)
    out = os.path.join(ЗДЕСЬ, 'out', '_замер_%s' % a.tag)
    sys.argv = ['paint_copy2.py', '--src', ИСТОЧНИК, '--out', out, '--side', str(a.side),
                '--seed', '5', '--stages', '1234', '--fast', '--без-обзора']
    т0 = time.perf_counter()
    pc.main()
    всего = time.perf_counter() - т0

    строки = ['прогон %d px: %.1f с' % (a.side, всего)]
    for имя, (n, s) in sorted(T.items(), key=lambda kv: -kv[1][1]):
        строки.append('%-28s %7d вызовов %8.3f с' % (имя, n, s))
    rep = '\n'.join(строки)
    print(rep, flush=True)
    os.makedirs(os.path.join(ЗДЕСЬ, 'out'), exist_ok=True)
    путь = os.path.join(ЗДЕСЬ, 'out', 'замер_%s.json' % a.tag)
    with open(путь, 'w', encoding='utf-8') as f:
        json.dump({'прогон_с': всего, 'стадии': T}, f, ensure_ascii=False, indent=1)
    print('записано:', путь)


if __name__ == '__main__':
    main()
