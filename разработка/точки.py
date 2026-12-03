# -*- coding: utf-8 -*-
"""точки.py — сравнить два листа и посчитать мелкие тёмные блобы («точки») на лице.

    python -X utf8 точки.py --a оптимизированный.png --b питон.png --out каталог

Точка = пиксель темнее локальной медианы на DARK и попавший в связную область площадью
до MAX_PX. Так ловятся именно мелкие изолированные крапины, а не нормальная живопись
(мазки крупные, тени — большими областями).
"""
import argparse
import os

import numpy as np
from PIL import Image
from scipy import ndimage as nd

# лицо в листе 3843x2880 (по превью: правая половина, глаза/нос/щёки)
ЛИЦО = (2500, 700, 3700, 1900)
DARK = 22          # насколько темнее локальной медианы
MAX_PX = 40        # площадь «точки», px
МЕДИАНА = 9        # окно локальной медианы


def блобы(пнг, бокс=ЛИЦО):
    im = Image.open(пнг).convert('RGB')
    x0, y0, x1, y1 = бокс
    a = np.asarray(im.crop(бокс), dtype=np.float32)
    L = a.mean(2)
    база = nd.median_filter(L, size=МЕДИАНА, mode='nearest')
    маска = (L < база - DARK)
    метки, n = nd.label(маска)
    площ = np.bincount(метки.ravel())
    мелкие = [i for i in range(1, n + 1) if 1 <= площ[i] <= MAX_PX]
    return dict(точек=len(мелкие), площадь=float(площ[мелкие].sum()) if мелкие else 0.0,
                всего_тёмных=int(маска.sum()), кроп=a.astype(np.uint8))


def main():
    а = argparse.ArgumentParser()
    а.add_argument('--a', required=True, help='оптимизированный')
    а.add_argument('--b', required=True, help='чистый питон')
    а.add_argument('--out', required=True)
    о = а.parse_args()
    os.makedirs(о.out, exist_ok=True)

    A = np.asarray(Image.open(о.a).convert('RGB'), dtype=np.int16)
    B = np.asarray(Image.open(о.b).convert('RGB'), dtype=np.int16)
    if A.shape != B.shape:
        raise SystemExit('размеры разные: %s vs %s' % (A.shape, B.shape))
    d = np.abs(A - B)
    print('оптимизированный vs питон: средн|Δ| %.3f · макс %d · пикселей >2: %d · >16: %d'
          % (d.mean(), d.max(), int((d.max(2) > 2).sum()), int((d.max(2) > 16).sum())))

    ра = блобы(о.a)
    рб = блобы(о.b)
    print('ЛИЦО · мелких тёмных точек: оптимизированный %d (площадь %d px) · питон %d (%d px)'
          % (ра['точек'], ра['площадь'], рб['точек'], рб['площадь']))
    print('      тёмных пикселей всего: %d vs %d' % (ра['всего_тёмных'], рб['всего_тёмных']))

    # кропы 1:1 бок о бок + увеличение ×3 центра лица
    Image.fromarray(ра['кроп']).save(os.path.join(о.out, 'лицо_оптимизированный.png'))
    Image.fromarray(рб['кроп']).save(os.path.join(о.out, 'лицо_питон.png'))
    h, w = ра['кроп'].shape[:2]
    стопка = Image.new('RGB', (w, h * 2), (24, 24, 24))
    стопка.paste(Image.fromarray(ра['кроп']), (0, 0))
    стопка.paste(Image.fromarray(рб['кроп']), (0, h))
    стопка.save(os.path.join(о.out, 'лицо_сравнение.png'))

    for имя, кар in (('увеличение_оптимизированный', ра['кроп']),
                     ('увеличение_питон', рб['кроп'])):
        и = Image.fromarray(кар)
        и = и.crop((300, 300, 700, 700)).resize((1200, 1200), Image.NEAREST)
        и.save(os.path.join(о.out, имя + '.png'))
    print('картинки:', о.out)


if __name__ == '__main__':
    main()