# -*- coding: utf-8 -*-
"""G2/STOP-1: агрегация трасс плотных стадий по дампам процессов-полос.

Запуск: python out\\_g2_gpu\\g2_trace_agg.py [trace2800]   (из разработки)
Печатает (и пишет g2_трасса_свод.txt):
  * wall полос и сводку процессов;
  * по каждому Rust-ядру: зовы, суммарное CPU-время (Σ по всем полосам), среднее;
  * по каждой python-обёртке стадии native.py: то же + время НЕ-ядра внутри стадии;
  * top размеров вызовов (для оценки пересылок GPU).
"""
import glob
import json
import os
import sys

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))


def загрузить(каталог):
    дампы = []
    for ф in sorted(glob.glob(os.path.join(ЗДЕСЬ, каталог, 'trace_*.json'))):
        try:
            d = json.load(open(ф, encoding='utf-8'))
        except Exception as е:
            print('!!! битый дамп', ф, е)
            continue
        if d['ядро'] or d['стадия']:
            дампы.append(d)
    return дампы


def main():
    каталог = sys.argv[1] if len(sys.argv) > 1 else 'trace2800'
    дампы = загрузить(каталог)
    стр = []
    стр.append('== трасса %s: процессов с ядрами %d (из %d дампов) ==' %
               (каталог, len(дампы), len(glob.glob(os.path.join(ЗДЕСЬ, каталог, 'trace_*.json')))))
    for d in дампы:
        стр.append('  pid %-7d жизнь %6.1f с · argv %s' %
                   (d['pid'], d['жизнь_сек'], ' '.join(d['argv'][1:3])[:60]))

    я, ст, разм = {}, {}, {}
    для_размера = {}
    for d in дампы:
        for и, (н, т) in d['ядро'].items():
            а = я.setdefault(и, [0, 0.0])
            а[0] += н
            а[1] += т
        for и, (н, т) in d['стадия'].items():
            а = ст.setdefault(и, [0, 0.0])
            а[0] += н
            а[1] += т
        for к, (н, т, б) in d['размер'].items():
            имя, сигн = к.split('\x00', 1)
            а = разм.setdefault(имя, {})
            р = а.get(сигн)
            if р is None:
                а[сигн] = [1, т, б]
            else:
                р[0] += 1
                р[1] += т
                р[2] += б

    Σя = sum(v[1] for v in я.values())
    Σст = sum(v[1] for v in ст.values())
    стр.append('')
    str_ = 'Σ по всем полосам: Rust-ядра %.1f с · стадии native.py %.1f с'
    стр.append(str_ % (Σя, Σст))

    стр.append('')
    стр.append('ядро (время внутри Rust, Σ по %d процессам):' % len(дампы))
    стр.append('  %-26s %9s %9s %10s' % ('имя', 'зовов', 'сек', 'мкс/зов'))
    for и, (н, т) in sorted(я.items(), key=lambda kv: -kv[1][1]):
        стр.append('  %-26s %9d %9.2f %10.1f' % (и, н, т, 1e6 * т / н))

    стр.append('')
    стр.append('стадия native.py (python+numpy+ядро целиком, Σ по полосам):')
    стр.append('  %-26s %9s %9s %10s' % ('имя', 'зовов', 'сек', 'мкс/зов'))
    for и, (н, т) in sorted(ст.items(), key=lambda kv: -kv[1][1]):
        ядр = я.get(и, [0, 0.0])
        стр.append('  %-26s %9d %9.2f %10.1f' % (и, н, т, 1e6 * т / н))

    # ядро-время по стадиям: имена ядер не совпадают с именами стадий — выкажем отдельно
    стр.append('')
    стр.append('размеры вызовов по стадиям (топ по суммарному CPU-времени):')
    for имя, сигны in sorted(разм.items(),
                             key=lambda kv: -sum(v[1] for v in kv[1].values())):
        топ = sorted(сигны.items(), key=lambda kv: -kv[1][1])[:6]
        Σт = sum(v[1] for v in сигны.values())
        стр.append('  %s: %d сигнатур, Σ %.2f с' % (имя, len(сигны), Σт))
        for с, (н, т, б) in топ:
            стр.append('     %6d зовов %8.2f с · входы %s Б/зов · %s' %
                       (н, т, format(б // н, ',d'), с[:150]))

    текст = '\n'.join(стр)
    with open(os.path.join(ЗДЕСЬ, 'g2_трасса_свод.txt'), 'w', encoding='utf-8') as f:
        f.write(текст + '\n')
    with open(os.path.join(ЗДЕСЬ, 'g2_трасса_агрегат.json'), 'w', encoding='utf-8') as f:
        json.dump({'каталог': каталог, 'процессов': len(дампы),
                   'полосы_сек': [d['жизнь_сек'] for d in дампы],
                   'ядро': я, 'стадия': ст, 'размер': разм}, f, ensure_ascii=False)
    print(текст)


if __name__ == '__main__':
    main()
