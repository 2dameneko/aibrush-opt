# -*- coding: utf-8 -*-
"""Довтор Ф0 (PLAN_APP.md §11): дозамер `times`/`fidelity`/`seam` с починенными позициями тайлов.

В `разработка/probe_preview.py` позиции считаются перепутанными шириной/высотой
(`в, ш = Image.open(...).size`), и на размере ≥512 координата x уходит в минус — кроп пустой,
PIL падает. 384² замерились до падения (медиана 7.1 с). Здесь тот же замер, но координаты
зажимаются в кадр; сам замерщик не правим (он только для чтения).

    python probe_fix.py            # times + fidelity + seam, всё в stdout
"""
import os
import statistics
import sys

ЗАПАС = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
РАЗРАБОТКА = os.path.join(ЗАПАС, 'разработка')
sys.path.insert(0, РАЗРАБОТКА)
import probe_preview as ПП  # noqa: E402

ПРОБЕЛ = 16  # px запаса от края: позиция «край» остаётся у края, но не за кадром


def позиция(ш, в, размер, доля_x, доля_y):
    х = max(0, min(int(ш * доля_x) - размер // 2, ш - размер))
    у = max(0, min(int(в * доля_y) - размер // 2, в - размер))
    return х, у


def times():
    ист = ПП.источник_листа()
    ш, в = ПП.Image.open(ист).size
    print('тайлы из исходника %d×%d (лист %d px), один процесс, --без-обзора' % (ш, в, ПП.ЛИСТ))
    for размер in ПП.РАЗМЕРЫ:
        если = []
        for имя, доля_x, доля_y in ПП.ПОЗИЦИИ:
            х, у = позиция(ш, в, размер, доля_x, доля_y)
            т, мд5 = ПП.прогон('paint_copy2.py',
                               ['--src', ПП.тайл_файл(ист, х, у, размер), '--side', str(размер),
                                '--seed', '5', '--stages', '1234', '--fast', '--без-обзора'],
                               't%d_%s' % (размер, имя))
            если.append(т)
            print('   %4d px · %-6s (%4d,%4d) %5.1f с · md5 %s' % (размер, имя, х, у, т, мд5),
                  flush=True)
        print('%-8s медиана %5.1f с (разброс %.1f с)' % ('%d²' % размер, statistics.median(если),
                                                         max(если) - min(если)), flush=True)


def fidelity():
    from лист_метрики import ssim
    ист = ПП.источник_листа()
    ш, в = ПП.Image.open(ист).size
    размер = 512
    х, у = позиция(ш, в, размер, 0.5, 0.5)

    т, м1 = ПП.прогон('paint_copy2.py', ['--src', ист, '--side', str(ПП.ЛИСТ), '--seed', '5',
                                         '--stages', '1234', '--fast', '--без-обзора'],
                      'fix_big_%d' % ПП.ЛИСТ)
    print('большой лист %d px: %.1f с · md5 %s' % (ПП.ЛИСТ, т, м1), flush=True)
    т, м2 = ПП.прогон('paint_copy2.py',
                      ['--src', ПП.тайл_файл(ист, х, у, размер), '--side', str(размер),
                       '--seed', '5', '--stages', '1234', '--fast', '--без-обзора'],
                      'fix_tile_%d' % размер)
    print('тайл %d² того же места (%d,%d): %.1f с · md5 %s' % (размер, х, у, т, м2), flush=True)

    import numpy as np
    а = np.asarray(ПП.Image.open(os.path.join(ПП.РАБОТА, 'fix_big_%d' % ПП.ЛИСТ,
                                              'copy.png')).convert('RGB'), np.float64)
    б = np.asarray(ПП.Image.open(os.path.join(ПП.РАБОТА, 'fix_tile_%d' % размер,
                                              'copy.png')).convert('RGB'), np.float64)
    d = np.abs(а[у:у + размер, х:х + размер] - б[:размер, :размер]).mean(2)

    yy, xx = np.mgrid[0:размер, 0:размер]
    до = np.minimum(np.minimum(xx, размер - 1 - xx), np.minimum(yy, размер - 1 - yy))
    print('\nнасколько врёт граница тайла (средний |Δ| по поясам от края, 0…255):')
    for а_б in ПП.КОШЕЛЬ:
        m = (до >= а_б[0]) & (до < а_б[1])
        if m.any():
            print('   %3d…%-5s px от края: |Δ| %6.2f · доля |Δ|>16: %5.1f %%'
                  % (а_б[0], '∞' if а_б[1] > 1000 else str(а_б[1]), d[m].mean(),
                     100.0 * (d[m] > 16).mean()))
    с = 384
    сдвиг = (размер - с) // 2
    print('\nсередина тайла (%d²): SSIM против большого листа %.4f · средний |Δ| %.2f'
          % (с, ssim(а[у + сдвиг:у + сдвиг + с, х + сдвиг:х + сдвиг + с].mean(2),
                     б[сдвиг:сдвиг + с, сдвиг:сдвиг + с].mean(2)),
             d[сдвиг:сдвиг + с, сдвиг:сдвиг + с].mean()))


def seam():
    ПП.seam()


if __name__ == '__main__':
    for имя in (sys.argv[1:] or ['times', 'fidelity', 'seam']):
        print('\n===== %s =====' % имя)
        globals()[имя]()
