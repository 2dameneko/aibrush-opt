# -*- coding: utf-8 -*-
"""G2: сводка клиентской статистики GPU-зовов (каталог из KIST_GPU_STATS).

    python -X utf8 out\\_g2_gpu\\g2_стат.py [каталог]   (из разработки)
"""
import glob
import json
import os
import sys

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))


def сводка(каталог):
    зов = гпу = мелко = откат = 0
    ждём = 0.0
    пикс = 0
    строки = []
    for ф in sorted(glob.glob(os.path.join(каталог, '*.json'))):
        try:
            d = json.load(open(ф, encoding='utf-8'))
        except (json.JSONDecodeError, ValueError):
            # процесс убит посреди записи: берём пред. версию дампа нельзя — пропускаем,
            # но ноль вносить в Σ зов нельзя тоже: считаем файл потерянным
            строки.append('%-14s (битый дамп)' % os.path.basename(ф))
            continue
        зов += d['зов']; гпу += d['гпу']; мелко += d['мелко']; откат += d['откат']
        ждём += d['ждём']; пикс += d['пикс']
        строки.append('%-14s зов=%5d гпу=%5d мелко=%5d откат=%d ждём=%6.1f с'
                      % (os.path.basename(ф), d['зов'], d['гпу'], d['мелко'],
                         d['откат'], d['ждём']))
    # сколько CPU-ядра заменяет GPU-работа: ядро rovnyat ~0.378 мкс/px (замер 86.8мс/229858px)
    замен = пикс * 0.378e-6
    итог = ('процессов %d · Σ зов %d · на GPU %d · мелко(CPU) %d · откат %d · '
            'Σ px %d · Σ ждём %.1f с · %.1f мс/зов · ~снято CPU-ядра %.1f с'
            % (len(строки), зов, гпу, мелко, откат, пикс, ждём,
               1e3 * ждём / max(гпу, 1), замен))
    text = итог + '\n' + '\n'.join(строки) + '\n'
    print(text)
    return text


if __name__ == '__main__':
    кат = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ЗДЕСЬ, 'stats2800')
    text = сводка(кат)
    open(os.path.join(ЗДЕСЬ, 'g2_стат_%s.txt' % os.path.basename(кат)), 'w',
         encoding='utf-8').write(text)
