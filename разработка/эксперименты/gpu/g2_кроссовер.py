# -*- coding: utf-8 -*-
"""G2/STOP-2: (1) SSIM/|Δ| лист GPU против листа дефолта; (2) кроссовер размеров
окна `_ровнять`: при каком числе пиксеров GPU-путь перестает быть быстрее CPU-ядра."""
import os
import subprocess
import sys
import time

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
РАЗР = os.path.abspath(os.path.join(ЗДЕСЬ, '..', '..'))
PY = r'C:\Users\lekhin\AppData\Local\Temp\opencode\aibrush-venv\Scripts\python.exe'


def метрики_между():
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    р = subprocess.run([PY, '-X', 'utf8', 'лист_метрики.py',
                        os.path.join('out', '_g2_gpu', 'лист_700_gpu'),
                        '--против', os.path.join('out', '_g2_gpu', 'лист_700_дефолт')],
                       cwd=РАЗР, env=env, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    print(р.stdout, р.stderr)
    open(os.path.join(ЗДЕСЬ, 'g2_метрики_gpu_против_дефолта.txt'), 'w',
         encoding='utf-8').write(р.stdout + '\n' + р.stderr)


def кроссовер():
    sys.path.insert(0, РАЗР)
    sys.path.insert(0, os.path.join(РАЗР, 'windll_patch'))
    sys.path.insert(0, os.path.join(os.path.dirname(РАЗР), 'движок'))
    os.environ['KIST_GPU'] = '1'
    import numpy as np
    import gpu
    import native
    native.поставить()
    б, р = native.б, native._РОВ
    assert gpu.доступен()
    строки = []
    for h, w in ((102, 140), (140, 200), (200, 290), (290, 420), (409, 562)):
        n = max(10, int(3e6 / (h * w)))
        г = np.random.default_rng(3)
        V = г.random((h, w)) * 1.1
        цв = (г.random((h, w, 3)) * 0.5 + 0.25)
        v2, ушло = np.empty_like(V), np.empty_like(V)
        аргс = (V.ctypes.data, v2.ctypes.data, цв.ctypes.data, h, w, 34.0, 0.75, 0.55,
                None, None, None, None, ушло.ctypes.data,
                р['ровно'], р['ровно_щель'], р['мениск'][0], р['мениск'][1], р['мениск'][2],
                р['ровно_тон'], р['полос'], р['пол'], р['потолок'], р['рассеяние'],
                native._СУММА_ГЛ, native.ВКС_ГЛ, native.ИКС_ГЛ)
        for _ in range(3):
            б.rovnyat_f64(*аргс)
        т0 = time.perf_counter()
        for _ in range(n):
            б.rovnyat_f64(*аргс)
        с = (time.perf_counter() - т0) / n
        for _ in range(3):
            gpu.ровнять(V, цв, 34.0, 0.75, 0.55, None, None, None, None)
        т0 = time.perf_counter()
        for _ in range(n):
            gpu.ровнять(V, цв, 34.0, 0.75, 0.55, None, None, None, None)
        g = (time.perf_counter() - т0) / n
        строки.append('%4dx%4d (%6d px): CPU %7.2f мс · GPU %7.2f мс · ×%.2f'
                      % (w, h, h * w, с * 1e3, g * 1e3, с / g))
        print(строки[-1], flush=True)
    open(os.path.join(ЗДЕСЬ, 'g2_кроссовер.txt'), 'w', encoding='utf-8')\
        .write('\n'.join(строки) + '\n')


if __name__ == '__main__':
    if 'кроссовер' in sys.argv:
        кроссовер()
    else:
        метрики_между()
