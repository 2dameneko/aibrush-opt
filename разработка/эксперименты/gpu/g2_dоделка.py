# -*- coding: utf-8 -*-
"""G2/STOP-2: контроль порога на 700 (GPU-прогон с KIST_GPU_MIN_PX=25000: все окна
мелкие → CPU-ядро → лист обязан снова быть золотым 5d5a6e4d) + метрики/кропы 2800
GPU против дефолта."""
import hashlib
import os
import subprocess
import sys

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
РАЗР = os.path.abspath(os.path.join(ЗДЕСЬ, '..', '..'))
PY = r'C:\Users\lekhin\AppData\Local\Temp\opencode\aibrush-venv\Scripts\python.exe'
SRC = os.path.join('out', 'source',
                   '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')
ЗОЛОТО = '5d5a6e4d16b55d4b3a2819963286b4ba'
КРОПЫ2800 = {'лицо': (1080, 780, 1780, 1480), 'тень': (60, 950, 760, 1650)}


def md5ф(п):
    h = hashlib.md5()
    with open(п, 'rb') as f:
        for ч in iter(lambda: f.read(1 << 20), b''):
            h.update(ч)
    return h.hexdigest()


def прогон700_с_порогом():
    out = os.path.join('out', '_g2_gpu', 'лист_700_gpu_порог')
    env = dict(os.environ, PYTHONPATH=r'..\движок;windll_patch',
               PYTHONIOENCODING='utf-8', KIST_GPU='1', KIST_GPU_MIN_PX='25000')
    import time
    with open(os.path.join(ЗДЕСЬ, 'log_лист_700_gpu_порог.txt'), 'w',
              encoding='utf-8', errors='replace') as лог:
        т0 = time.perf_counter()
        р = subprocess.run([PY, '-X', 'utf8', 'paint_copy2.py', '--src', SRC,
                            '--out', out, '--side', '700', '--seed', '5',
                            '--stages', '1234', '--fast'],
                           cwd=РАЗР, stdout=лог, stderr=subprocess.STDOUT, env=env)
        wall = time.perf_counter() - т0
    м = md5ф(os.path.join(РАЗР, out, 'copy.png'))
    print('700 GPU+порог: wall %.1f с rc=%d md5=%s · золото: %s'
          % (wall, р.returncode, м[:16], 'ДА' if м == ЗОЛОТО else 'НЕТ'))
    return м == ЗОЛОТО


def метрики2800():
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    р = subprocess.run([PY, '-X', 'utf8', 'лист_метрики.py',
                        os.path.join('out', '_g2_gpu', 'лист_2800_дефолт'),
                        os.path.join('out', '_g2_gpu', 'лист_2800_gpu')],
                       cwd=РАЗР, env=env, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    print(р.stdout, р.stderr)
    open(os.path.join(ЗДЕСЬ, 'g2_метрики_2800.txt'), 'w',
         encoding='utf-8').write(р.stdout + '\n' + р.stderr)
    # SSIM/|Δ| лист GPU против листа дефолта, по яркости
    import numpy as np
    sys.path.insert(0, РАЗР)
    from PIL import Image
    import лист_метрики as Л
    d = np.asarray(Image.open(os.path.join(
        РАЗР, 'out/_g2_gpu/лист_2800_дефолт/copy.png')).convert('L'), np.float64)
    g = np.asarray(Image.open(os.path.join(
        РАЗР, 'out/_g2_gpu/лист_2800_gpu/copy.png')).convert('L'), np.float64)
    д = g - d
    с = ('лист_2800_gpu против листа дефолта (2800px): '
         'max|Δ| %.0f / 255 · средн|Δ| %.5f / 255 · SSIM %.6f\n'
         % (np.abs(д).max(), abs(д.mean()), Л.ssim(d / 255, g / 255)))
    print(с)
    open(os.path.join(ЗДЕСЬ, 'g2_метрики_2800.txt'), 'a',
         encoding='utf-8').write(с)


def кропы2800():
    from PIL import Image
    кат = os.path.join(ЗДЕСЬ, 'кропы')
    os.makedirs(кат, exist_ok=True)
    for реж, имя in (('def', 'лист_2800_дефолт'), ('gpu', 'лист_2800_gpu')):
        im = Image.open(os.path.join(РАЗР, 'out', '_g2_gpu', имя, 'copy.png')).convert('RGB')
        for ким, box in КРОПЫ2800.items():
            im.crop(box).save(os.path.join(кат, 'п2800_%s_%s.png' % (реж, ким)))
    for ким in КРОПЫ2800:
        a = Image.open(os.path.join(кат, 'п2800_def_%s.png' % ким))
        b = Image.open(os.path.join(кат, 'п2800_gpu_%s.png' % ким))
        п = Image.new('RGB', (a.width * 2 + 8, a.height), (255, 255, 255))
        п.paste(a, (0, 0))
        п.paste(b, (a.width + 8, 0))
        п.save(os.path.join(кат, 'п2800_рядом_%s.png' % ким))
    print('кропы 2800 записаны в', кат)


if __name__ == '__main__':
    прогон700_с_порогом()
    метрики2800()
    кропы2800()
