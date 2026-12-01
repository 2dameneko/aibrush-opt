# -*- coding: utf-8 -*-
"""Проба Ф0 приложения (PLAN_APP.md §11): честен ли и сколько стоит тайл 1:1.

    python probe_preview.py times      # таблица времени тайлов 384/512/768/1024 × 3 позиции
    python probe_preview.py fidelity   # тот же фрагмент в большом листе против тайла: |Δ| по
                                       # удалению от края тайла — насколько широка врущая граница
    python probe_preview.py seam       # цена и полезность шов-полосы (узкий кадр через границы полос)
    python probe_preview.py all        # всё сразу (только на свободном стенде!)

Почему тайл вообще может быть честным: `--кисть` множит абсолютные пиксели кистей, а `--side`
только сжимает исходник (`load_source`). Значит тайл, вырезанный из уже отмасштабированного до
размера листа исходника и отрендеренный в своём масштабе, содержит те же мазки в тех же пикселях.

Что тайл показать не может: край (мазки через границу кадра обрезаются) и шов (его в тайле нет).
Первое — меряем в `fidelity`, второе — в `seam`.

Стенд: прогоны одиночные, один процесс, `--без-обзора`; соседние процессы портят время, поэтому
`times` и `seam` надо гонять, когда ничего не красится.
"""
import hashlib
import os
import statistics
import subprocess
import sys
import time

import numpy as np
from PIL import Image

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
ИСТОЧНИК = os.path.join(ЗДЕСЬ, 'out', 'source',
                        '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')
ПИ = os.path.join(ЗДЕСЬ, '..', 'движок')
ШИМ = os.path.join(ЗДЕСЬ, 'windll_patch')
РАБОТА = os.path.join(ЗДЕСЬ, 'out', '_probe')

# позиции тайла как доли кадра: угол масс, центр, крайний свет — разные по сложности места
ПОЗИЦИИ = (('массы', 0.20, 0.20), ('центр', 0.50, 0.50), ('край', 0.78, 0.32))
ЛИСТ = 1400                       # масштаб листа, в котором живут тайлы (2800 дороже в 4 раза)
РАЗМЕРЫ = (384, 512, 768, 1024)   # кандидатные размеры тайла
КОШЕЛЬ = ((0, 16), (16, 32), (32, 64), (64, 128), (128, 10 ** 6))   # пояса от края тайла


def окружение():
    е = dict(os.environ)
    е['PYTHONPATH'] = os.pathsep.join([ПИ, ШИМ, е.get('PYTHONPATH', '')])
    е['PYTHONIOENCODING'] = 'utf-8'
    return е


def источник_листа(лист=ЛИСТ):
    """Исходник, отмасштабированный так же, как его видит конвейер (`load_source`)."""
    путь = os.path.join(РАБОТА, 'src_%d.png' % лист)
    if not os.path.exists(путь):
        os.makedirs(РАБОТА, exist_ok=True)
        им = Image.open(ИСТОЧНИК).convert('RGB')
        k = лист / float(max(им.size))
        if k < 1.0:
            им = им.resize((int(round(им.size[0] * k)), int(round(им.size[1] * k))), Image.LANCZOS)
        им.save(путь)
    return путь


def тайл_файл(ист, х, у, размер):
    путь = os.path.join(РАБОТА, 'tile_%d_%d_%d.png' % (размер, х, у))
    if not os.path.exists(путь):
        a = np.asarray(Image.open(ист))
        a = a[у:у + размер, х:х + размер]
        Image.fromarray(a).save(путь)
    return путь


def прогон(скрипт, аргументы, каталог):
    """Одиночный прогон конвейера; возвращает (стена_с, md5 copy.png)."""
    путь = os.path.join(РАБОТА, каталог)
    т0 = time.perf_counter()
    r = subprocess.run([PY, '-X', 'utf8', скрипт, '--out', путь] + аргументы,
                       cwd=ЗДЕСЬ, env=окружение(), stdout=subprocess.DEVNULL,
                       stderr=subprocess.STDOUT)
    т = time.perf_counter() - т0
    копия = os.path.join(путь, 'copy.png')
    if r.returncode != 0 or not os.path.exists(копия):
        print('   %s упал (код %d) — %s' % (скрипт, r.returncode, каталог))
        return т, None
    return т, hashlib.md5(open(копия, 'rb').read()).hexdigest()[:8]


def times():
    ист = источник_листа()
    в, ш = Image.open(ист).size
    print('тайлы из исходника %d×%d (лист %d px), один процесс, --без-обзора' % (ш, в, ЛИСТ))
    print('%-8s %8s  %s' % ('тайл', 'медиана', 'позиции'))
    for размер in РАЗМЕРЫ:
        если = []
        for имя, доля_x, доля_y in ПОЗИЦИИ:
            х = min(int(ш * доля_x) - размер // 2, ш - размер)
            у = min(int(в * доля_y) - размер // 2, в - размер)
            т, мд5 = прогон('paint_copy2.py',
                            ['--src', тайл_файл(ист, х, у, размер), '--side', str(размер),
                             '--seed', '5', '--stages', '1234', '--fast', '--без-обзора'],
                            't%d_%s' % (размер, имя))
            если.append(т)
            print('   %4d px · %-6s %5.1f с · md5 %s' % (размер, имя, т, мд5), flush=True)
        print('%-8s %8.1f  (разброс %.1f с)' % ('%d²' % размер, statistics.median(если),
                                                max(если) - min(если)))


def fidelity():
    """Сравнивает один и тот же фрагмент: из большого листа и как отдельный тайл."""
    from лист_метрики import ssim
    ист = источник_листа()
    в, ш = Image.open(ист).size
    размер = 512
    х = min(int(ш * 0.5) - размер // 2, ш - размер)
    у = min(int(в * 0.5) - размер // 2, в - размер)

    т, м1 = прогон('paint_copy2.py', ['--src', ист, '--side', str(ЛИСТ), '--seed', '5',
                                      '--stages', '1234', '--fast', '--без-обзора'], 'big_%d' % ЛИСТ)
    print('большой лист %d px: %.1f с · md5 %s' % (ЛИСТ, т, м1), flush=True)
    т, м2 = прогон('paint_copy2.py', ['--src', тайл_файл(ист, х, у, размер), '--side', str(размер),
                                      '--seed', '5', '--stages', '1234', '--fast', '--без-обзора'],
                   'tile_%d' % размер)
    print('тайл %d² того же места: %.1f с · md5 %s' % (размер, т, м2), flush=True)

    а = np.asarray(Image.open(os.path.join(РАБОТА, 'big_%d' % ЛИСТ, 'copy.png')).convert('RGB'),
                   np.float64)[у:у + размер, х:х + размер]
    б = np.asarray(Image.open(os.path.join(РАБОТА, 'tile_%d' % размер, 'copy.png')).convert('RGB'),
                   np.float64)[:размер, :размер]
    d = np.abs(а - б).mean(2)

    yy, xx = np.mgrid[0:размер, 0:размер]
    до = np.minimum(np.minimum(xx, размер - 1 - xx), np.minimum(yy, размер - 1 - yy))
    print('\nнасколько врёт граница тайла (средний |Δ| по поясам от края, 0…255):')
    for а_б in КОШЕЛЬ:
        m = (до >= а_б[0]) & (до < а_б[1])
        if m.any():
            print('   %3d…%-5s px от края: |Δ| %6.2f · доля |Δ|>16: %5.1f %%'
                  % (а_б[0], '∞' if а_б[1] > 1000 else str(а_б[1]), d[m].mean(),
                     100.0 * (d[m] > 16).mean()))
    с = 384
    сдвиг = (размер - с) // 2
    print('\nсередина тайла (%d², не тронутая границей): SSIM против большого листа %.4f · '
          'средний |Δ| %.2f' % (с, ssim(а[сдвиг:сдвиг + с, сдвиг:сдвиг + с].mean(2),
                                        б[сдвиг:сдвиг + с, сдвиг:сдвиг + с].mean(2)),
                                d[сдвиг:сдвиг + с, сдвиг:сдвиг + с].mean()))
    print('\nВывод читать так: пояс, где |Δ| держится на уровне середины, — показывать можно; '
          'пояс у края с |Δ| заметно больше — затемнять во вьювере (PLAN_APP.md §8).')


def seam():
    """Цена и польза шов-полосы: кадр 1400×512 через границы трёх полос."""
    ист = источник_листа()
    а = np.asarray(Image.open(ист))
    в, ш = а.shape[:2]
    высота = 512                                   # ≥ 4 ширин самой крупной кисти (130 px),
    путь = os.path.join(РАБОТА, 'strip_%d.png' % высота)  #   иначе полоса про тонкие мазки молчит
    if not os.path.exists(путь):
        у = (в - высота) // 2
        Image.fromarray(а[у:у + высота]).save(путь)

    for гало in (48, 160):
        каталог = 'strip_g%d' % гало
        т, мд5 = прогон('paint_bands.py',
                        ['--src', путь, '--side', str(ЛИСТ), '--seed', '5', '--stages', '1234',
                         '--fast', '--полосы', '3', '--ось', 'x', '--гало', str(гало),
                         '--без-журнала'], каталог)
        print('шов-полоса 1400×%d, 3 полосы, гало %d: %.1f с · md5 %s'
              % (высота, гало, т, мд5), flush=True)
        r = subprocess.run([PY, '-X', 'utf8', 'лист_метрики.py', os.path.join(РАБОТА, каталог),
                            '--источник', путь, '--полосы', '3', '--ось', 'x'],
                           cwd=ЗДЕСЬ, env=окружение(), capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        for с in (r.stdout or '').strip().splitlines():
            print('   ' + с)


if __name__ == '__main__':
    режим = sys.argv[1] if len(sys.argv) > 1 else 'all'
    os.makedirs(РАБОТА, exist_ok=True)
    print('исходник', ИСТОЧНИК, '·', hashlib.md5(open(ИСТОЧНИК, 'rb').read()).hexdigest()[:8])
    for имя in (('times', 'fidelity', 'seam') if режим == 'all' else (режим,)):
        print('\n===== %s =====' % имя)
        globals()[имя]()
