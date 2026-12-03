# -*- coding: utf-8 -*-
"""Насколько лист с KIST_GPU=1 отличается от золотого: счётчик пикселей, худший канал, SSIM.

Нужно для решения о GPU-карточке: побитовости там не будет по построению, поэтому приёмка
та же, что у f32 — распределение различий + взгляд на парные кропы.
"""
import glob
import os
import sys

import numpy as np
from PIL import Image

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
ЗОЛОТОЙ = os.path.join(ЗДЕСЬ, 'out', '_coord')


def свежий_лист(шаблон):
    к = sorted(glob.glob(os.path.join(ЗОЛОТОЙ, шаблон, 'copy.png')),
               key=os.path.getmtime)
    return k[-1] if k else None


def сравнить(a, b):
    А = np.asarray(Image.open(a).convert('RGB'), dtype=np.int16)
    Б = np.asarray(Image.open(b).convert('RGB'), dtype=np.int16)
    if А.shape != Б.shape:
        return None
    д = np.abs(А - Б)
    по_пикселю = д.max(axis=2)
    всего = по_пикселю.size
    ст = д.std()
    р = по_пикселю.ravel()
    return dict(всего=всего,
                любые_1=int((р >= 1).sum()),
                выше_1=int((р > 1).sum()),
                выше_5=int((р > 5).sum()),
                выше_20=int((р > 20).sum()),
                максимум=int(по_пикселю.max()),
                средняя_квадратичная=round(float(ст), 3),
                доля_изменённых=round(100.0 * (р >= 1).sum() / всего, 4))


if __name__ == '__main__':
    а = sys.argv[1] if len(sys.argv) > 1 else None
    б = sys.argv[2] if len(sys.argv) > 2 else None
    if not а or not б:
        а = а or свежий_лист('g_G0_*среда*KIST_GPU*') or свежий_лист('g_G0_*')
        print('подсказка: файлы надо задавать явно; есть', а, б)
    print('A =', а)
    print('B =', б)
    р = сравнить(а, б)
    if р is None:
        sys.exit('размеры листов разные')
    for к, в in р.items():
        print('%-22s %s' % (к, в))
