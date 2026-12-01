# -*- coding: utf-8 -*-
"""Куда уходит время внутри шага мазка — построчно, без вранья cProfile.

`cProfile` добавляет ~0,5 мкс на ВЫЗОВ функции; на листе их миллионы, и из-за этого «мелкие
частые» функции в его отчёте раздуты. line_profiler считает время по СТРОКАМ тела функции и
почти ничего не добавляет, поэтому им можно мерить то, что профайлером не видно: 18,7 «своих»
секунд `положить_мазок` и 3,7 с `в_плёнку`.

    python lines.py --side 900                 # с нативными ядрами
    python lines.py --side 900 --без           # эталон, numpy

Отчёт пишет в `out/_lines.txt` и печатает верх по суммарному времени.
"""
import argparse
import os
import sys
import time

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)
import paint_copy2 as pc        # noqa: E402,F401  — он ставит каталог движка в sys.path

# функции, которые разбираем построчно: шаг мазка целиком и его самые горячие блоки
ФИ = [
    ('укладка', 'положить_мазок'),
    ('укладка', '_текучая'),
    ('укладка', '_ровнять'),
    ('укладка', '_разровнять'),
    ('укладка', '_брызги2'),
    ('укладка', '_сплошь'),
    ('укладка', '_вмешать'),
    ('укладка', '_зона_кома'),
    ('укладка', '_валик_бока'),
    ('укладка', '_разлить'),
    ('укладка', '_след_текучей'),
    ('срастание', 'в_плёнку'),
    ('срастание', 'перелив'),
    ('срастание', 'сойти'),
    ('борозда', 'борозды'),
    ('борозда', 'тон_борозды'),
    ('быстро', 'зажать'),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=r'E:\Neural\photocraft\work\733\733_matte_final.png')
    ap.add_argument('--out', default=os.path.join(ЗДЕСЬ, 'out', '_lines'))
    ap.add_argument('--side', type=int, default=900)
    ap.add_argument('--stages', default='1234')
    ap.add_argument('--seed', type=int, default=5)
    ap.add_argument('--без', action='store_true', help='без нативных ядер')
    a = ap.parse_args()

    if not a.без:
        import native
        native.поставить()

    import importlib
    from line_profiler import LineProfiler
    lp = LineProfiler()
    goals = {}
    for имя_мод, имя_ф in ФИ:
        мод = importlib.import_module('кисть.' + имя_мод)
        ф = getattr(мод, имя_ф, None)
        if ф is not None:
            goals[ф] = (имя_мод, имя_ф)
            lp.add_function(ф)

    # `from .модуль import функция` — отдельная связь в каждом модуле, правим и там,
    # иначе вызовы пойдут мимо обёртки и строки окажутся пустыми
    цели = {id(ф) for ф in goals}
    for имя, м in list(sys.modules.items()):
        if not имя.startswith('кисть'):
            continue
        for атр in list(vars(м)):
            try:
                ф = getattr(м, атр)
            except Exception:
                continue
            if id(ф) in цели:
                setattr(м, атр, lp(ф))

    sys.argv = ['x', '--src', a.src, '--out', a.out, '--side', str(a.side),
                '--seed', str(a.seed), '--stages', a.stages, '--fast']
    t0 = time.time()
    pc.main()
    всего = time.time() - t0

    стат = lp.get_stats()
    import io
    буфер = io.StringIO()
    lp.print_stats(stream=буфер, output_unit=0.001)
    текст = буфер.getvalue()
    путь = os.path.join(ЗДЕСЬ, 'out', '_lines.txt')
    with open(путь, 'w', encoding='utf-8') as f:
        f.write('прогон %.1f с, лист %d px, без нативных: %s\n' % (всего, a.side, a.без))
        f.write(текст)

    # разбор текстового отчёта: «File:» задаёт модуль, строки с номером — замеры.
    # Time и Perhit в миллисекундах (output_unit=0.001)
    import linecache
    строки = []
    мод = '?'
    for с in текст.split('\n'):
        ст = с.strip()
        if ст.startswith('File:'):
            мод = os.path.basename(ст.split(':', 1)[1].strip()).replace('.py', '')
            continue
        ч = ст.split()
        if len(ч) < 6 or not ч[0].isdigit():
            continue
        try:
            ном, хиты, мс, за_вызов_мс = int(ч[0]), int(ч[1]), float(ч[2]), float(ч[3])
        except ValueError:
            continue
        if хиты == 0 or мс <= 0:
            continue
        тело = с.split(None, 5)[5] if len(с.split(None, 5)) > 5 else ''
        строки.append((мс / 1000.0, хиты, за_вызов_мс * 1000.0, '%s:%d' % (мод, ном), тело[:72]))
    строки.sort(reverse=True)
    print('прогон %.1f с · построчный отчёт → %s' % (всего, путь))
    print('\nверх по времени строк:')
    print('%-24s %8s %9s %9s  %s' % ('место', 'сек', 'вызовов', 'мкс/выз', 'код'))
    for полное, хиты, мкс, место, тело in строки[:40]:
        print('%-24s %8.2f %9d %9.2f  %s' % (место, полное, хиты, мкс, тело))


if __name__ == '__main__':
    main()
