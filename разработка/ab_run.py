# -*- coding: utf-8 -*-
"""A/B правок обвязок native.py: чередовать базис из HEAD и рабочую версию, замерять лист.

    python ab_run.py            # 3 раунда по (база, правки) на листе 1400 px
    python ab_run.py 1          # один раунд (быстрая прикидка)

Лист обязан быть побитово одним и тем же с обеих сторон, иначе правки не годятся в принципе.
Медиана по раундам — потому что одиночный прогон на общем стенде гуляет на секунды.
"""

import os
# Временной каталог разработки: раньше здесь был жёстко прописан путь конкретной
# машины; теперь — система. (для воспроизведения замеров без личных путей)
import tempfile as _tf
_TEMP = os.path.join(_tf.gettempdir(), 'opencode')
import hashlib
import os
import statistics
import subprocess
import sys
import time

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
ФАЙЛ = os.path.join(ЗДЕСЬ, 'native.py')
ПРАВКИ = os.path.join(_TEMP, 'native_new.py')
РЕПО = os.path.dirname(ЗДЕСЬ)
ИСТОЧНИК = os.path.join(ЗДЕСЬ, 'out', 'source',
                        '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')
ЭТАЛОН = 'ebc9bb5a8696c01caf32a85dba0d3f87'     # 1400 px, copy.png (полный md5!)
# 04.12: в движке включено «светлое кольцо»; с --кольцо 0 лист прежний,
# adbc5ff8f456f4cbea25d664efd84446
ПИ = os.path.join(ЗДЕСЬ, '..', 'движок')
ШИМ = os.path.join(ЗДЕСЬ, 'windll_patch')


def поставить(режим):
    if режим == 'new':
        б = open(ПРАВКИ, 'rb').read()
    else:
        б = subprocess.run(['git', 'show', 'HEAD:разработка/native.py'], cwd=РЕПО,
                           stdout=subprocess.PIPE, check=True).stdout
    open(ФАЙЛ, 'wb').write(б)
    return б


def прогон(режим, каталог):
    е = dict(os.environ)
    е['PYTHONPATH'] = os.pathsep.join([ПИ, ШИМ, е.get('PYTHONPATH', '')])
    е['PYTHONIOENCODING'] = 'utf-8'
    т0 = time.perf_counter()
    subprocess.run([sys.executable, '-X', 'utf8', 'paint_copy2.py', '--src', ИСТОЧНИК,
                    '--out', os.path.join(ЗДЕСЬ, 'out', каталог), '--side', '1400',
                    '--seed', '5', '--stages', '1234', '--fast'],
                   cwd=ЗДЕСЬ, env=е, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
                   check=True)
    т = time.perf_counter() - т0
    мд5 = hashlib.md5(open(os.path.join(ЗДЕСЬ, 'out', каталог, 'copy.png'), 'rb').read()).hexdigest()
    return т, мд5


def main():
    р = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    если = open(ФАЙЛ, 'rb').read()
    if not os.path.exists(ПРАВКИ):
        open(ПРАВКИ, 'wb').write(если)
        print('рабочая версия сохранена в', ПРАВКИ)
    времена = {'base': [], 'new': []}
    совпало = True
    try:
        for н in range(р):
            for режим in ('base', 'new'):
                поставить(режим)
                т, мд5 = прогон(режим, '_ab_%s' % режим)
                времена[режим].append(т)
                ок = мд5 == ЭТАЛОН
                совпало &= ок
                print('раунд %d · %-4s: %5.1f с · md5 %s %s' % (н + 1, режим, т, мд5[:16],
                                                                '' if ок else '≠ ЭТАЛОН!'))
    finally:
        open(ФАЙЛ, 'wb').write(open(ПРАВКИ, 'rb').read())
        print('\nnative.py возвращён к рабочей версии')
    б, нв =statistics.median(времена['base']), statistics.median(времена['new'])
    print('\nмедиана базис %5.1f с · правки %5.1f с · дельта %+.1f с (%.1f %%)'
          % (б, нв, нв - б, 100 * (нв - б) / б))
    print('лист побитово эталонный с обеих сторон:', 'да' if совпало else 'НЕТ')


if __name__ == '__main__':
    main()
