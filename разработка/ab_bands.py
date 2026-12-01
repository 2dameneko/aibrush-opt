# -*- coding: utf-8 -*-
"""A/B правок обвязок на ПОЛОСАХ: 8 процессов, 1400 px.

Одиночный лист не показал разницы (медиана +0,1 с). Полосы — другой режим: там N процессов
 concurrently аллоцируют одни и те же временные массивы, и пул буферов на нить либо экономит
 allocator, либо добавляет давления в память. Мерить надо именно так.

    python ab_bands.py            # по одному прогону на версию
    python ab_bands.py 2          # по два прогона
"""
import hashlib
import os
import subprocess
import sys
import time

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)
import ab_run                                            # noqa: E402

ИСТОЧНИК = ab_run.ИСТОЧНИК
ПИ, ШИМ = ab_run.ПИ, ab_run.ШИМ
# 8 полос, 1400 px, гало 160, без журналов, ось по умолчанию (y). Полный md5!
ЭТАЛОН = 'e1300ceb2f6decba23cd5aad39b6fdf4'


def прогон(режим, каталог):
    е = dict(os.environ)
    е['PYTHONPATH'] = os.pathsep.join([ПИ, ШИМ, е.get('PYTHONPATH', '')])
    е['PYTHONIOENCODING'] = 'utf-8'
    т0 = time.perf_counter()
    subprocess.run([sys.executable, '-X', 'utf8', 'paint_bands.py', '--src', ИСТОЧНИК,
                    '--out', os.path.join(ЗДЕСЬ, 'out', каталог), '--side', '1400',
                    '--seed', '5', '--stages', '1234', '--fast', '--полосы', '8',
                    '--гало', '160', '--без-журнала'],
                   cwd=ЗДЕСЬ, env=е, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
                   check=True)
    т = time.perf_counter() - т0
    мд5 = hashlib.md5(open(os.path.join(ЗДЕСЬ, 'out', каталог, 'copy.png'), 'rb').read()).hexdigest()
    return т, мд5


def main():
    р = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    время, все_те_же = {}, True
    try:
        for н in range(р):
            for режим in ('base', 'new'):
                ab_run.поставить(режим)
                т, мд5 = прогон(режим, '_abb_%s' % режим)
                время.setdefault(режим, []).append(т)
                все_те_же &= мд5 == ЭТАЛОН
                print('прогон %d · %-4s: %5.1f с · md5 %s %s'
                      % (н + 1, режим, т, мд5[:16], '' if мд5 == ЭТАЛОН else '≠ ЭТАЛОН'))
    finally:
        ab_run.поставить('new')
        print('\nnative.py возвращён к рабочей версии')
    б, нв = min(время['base']), min(время['new'])
    print('\nполосы: базис %5.1f с · правки %5.1f с · дельта %+.1f с (%.1f %%)\nлист эталонный: %s'
          % (б, нв, нв - б, 100 * (нв - б) / б, 'да' if все_те_же else 'НЕТ'))


if __name__ == '__main__':
    main()
