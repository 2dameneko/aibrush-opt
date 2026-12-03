# -*- coding: utf-8 -*-
"""слои_по_глубине.py — три разно-детализированных листа + карта глубин → слои для DOF.

Логика (painter's algorithm, как в Photoshop):
  низ   — самая грубая картина, непрозрачная;
  середина — средняя, альфа = плавный переход по глубине (тёмное → серое);
  верх  — детальная, альфа = переход (серое → светлое).
Сумма альф не нужна: верх перекрывает середину там, где его альфа 1, поэтому дырок нет.

Порог берём по ПЕРЦЕНТИЛЯМ глубины (эквалайз), а не по абсолютной яркости: у карт глубин
часто 15–20 % пикселей забиты чистым чёрным, и жёсткие «0..85 / 85..170 / 170..255» дали бы
совсем не треть кадра на слой.

    python -X utf8 слои_по_глубине.py --грубая b085.png --средняя b057.png \\
        --детальная b040.png --глубина depth.png --out "...\\for_blend\\слои"

Пишет: маска_средняя.png, маска_детальная.png, слой_1_грубый.png (RGB),
слой_2_средний.png, слой_3_детальный.png (RGBA), композит.png, глубина_эквалайз.png,
README.txt. PSD собирается отдельно photocraft-cli (см. README).
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image

# пороги по эквалайзованной глубине (0 — самые чёрные, 1 — самые светлые)
Т_НИЗ = (0.25, 0.41)     # грубая → средняя
Т_ВЕРХ = (0.59, 0.75)    # средняя → детальная


def гладкий(x, a, b):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def эквалайз(L):
    """8-бит → равномерный ранг (0..1): LUT по гистограмме, без сортировки 27 Мп."""
    г = np.bincount(L.ravel(), minlength=256).astype(np.float64)
    ц = np.cumsum(г) / L.size
    return ц.astype(np.float32)          # ц[v] = доля пикселей темнее v


def сохранить(массив, путь, режим):
    Image.fromarray(массив, режим).save(путь, compress_level=6)


def main():
    а = argparse.ArgumentParser()
    а.add_argument('--грубая', required=True)
    а.add_argument('--средняя', required=True)
    а.add_argument('--детальная', required=True)
    а.add_argument('--глубина', required=True)
    а.add_argument('--out', required=True)
    о = а.parse_args()
    os.makedirs(о.out, exist_ok=True)

    г = np.asarray(Image.open(о.глубина).convert('L'), dtype=np.uint8)
    h, w = г.shape
    print('глубина %dx%d · чёрных (<8) %.1f %%' % (w, h, 100.0 * (г < 8).mean()))

    ц = эквалайз(г)
    t = ц[г]                                   # эквалайзованная глубина 0..1, float32
    t = np.clip((t - t.min()) / max(1e-6, t.max() - t.min()), 0, 1)
    маска_с = (гладкий(t, *Т_НИЗ) * 255.0 + 0.5).astype(np.uint8)
    маска_д = (гладкий(t, *Т_ВЕРХ) * 255.0 + 0.5).astype(np.uint8)

    сохранить((t * 255).astype(np.uint8), os.path.join(о.out, 'глубина_эквалайз.png'), 'L')
    сохранить(маска_с, os.path.join(о.out, 'маска_средняя.png'), 'L')
    сохранить(маска_д, os.path.join(о.out, 'маска_детальная.png'), 'L')
    print('маски: средняя покрывает %.1f %% кадра, детальная %.1f %% (альфа > 127)' % (
        100.0 * (маска_с > 127).mean(), 100.0 * (маска_д > 127).mean()))

    грубая = np.asarray(Image.open(о.грубая).convert('RGB'), dtype=np.uint8)
    for имя, путь in (('грубая', о.грубая), ('средняя', о.средняя), ('детальная', о.детальная)):
        im = Image.open(путь)
        if im.size != (w, h):
            sys.exit('%s: размер %s, а глубина %s' % (имя, im.size, (w, h)))

    Image.fromarray(грубая).save(os.path.join(о.out, 'слой_1_грубый.png'), compress_level=6)
    средняя = np.asarray(Image.open(о.средняя).convert('RGB'), dtype=np.uint8)
    детальная = np.asarray(Image.open(о.детальная).convert('RGB'), dtype=np.uint8)

    for имя, rgb, маска in (('слой_2_средний.png', средняя, маска_с),
                            ('слой_3_детальный.png', детальная, маска_д)):
        rgba = np.dstack([rgb, маска])
        Image.fromarray(rgba, 'RGBA').save(os.path.join(о.out, имя), compress_level=6)
        print('записан', имя)

    # проверочный композит ровно по правилу «over» с прямыми альфами
    a2 = (маска_с.astype(np.float32) / 255.0)[..., None]
    a3 = (маска_д.astype(np.float32) / 255.0)[..., None]
    C1 = грубая.astype(np.float32)
    C2 = средняя.astype(np.float32)
    C3 = детальная.astype(np.float32)
    C = a3 * C3 + (1.0 - a3) * (a2 * C2 + (1.0 - a2) * C1)
    C = np.clip(C + 0.5, 0, 255).astype(np.uint8)
    Image.fromarray(C).save(os.path.join(о.out, 'композит.png'), compress_level=6)

    im = Image.fromarray(C)
    k = 1400.0 / im.width
    im.resize((1400, max(1, int(round(im.height * k)))), Image.LANCZOS) \
        .save(os.path.join(о.out, 'композит_превью.png'))

    with open(os.path.join(о.out, 'README.txt'), 'w', encoding='utf-8') as ф:
        ф.write(
            'Слои для DOF-размытия по карте глубин\n'
            '=====================================\n'
            'Снизу вверх:\n'
            '  слой_1_грубый.png     — самая грубая живопись, непрозрачный, глубины 0…33 %%\n'
            '  слой_2_средний.png    — средняя, альфа = маска_средняя (переход 25…41 %%)\n'
            '  слой_3_детальный.png  — детальная, альфа = маска_детальная (переход 59…75 %%)\n'
            'Пороги — по перцентилям глубины (эквалайз), поэтому каждый слой получает\n'
            'примерно треть кадра; абсолютная яркость карты тут не годится (17 %% нулей).\n\n'
            'Как собирать DOF: размывайте каждый слой своим радиусом (дальний — сильнее,\n'
            'детальный — почти без размытия) и складывайте снизу вверх как обычно; маски уже\n'
            'в альфе, поэтому «ступенек» между зонами не будет. Если нужен более гладкий\n'
            'переход, увеличьте перекрытие масок (Т_НИЗ/Т_ВЕРХ в слои_по_глубине.py).\n\n'
            'Файлы: композит.png — проверка сборки (over с прямыми альфами), композит_превью.png\n'
            '— 1400 px, глубина_эквалайз.png — карта после выравнивания гистограммы.\n')

    print('готово:', os.path.abspath(о.out))
    print('композит: средн|Δ| к детальному %.2f, к грубому %.2f' % (
        float(np.abs(C.astype(np.int16) - C3.astype(np.int16)).mean()),
        float(np.abs(C.astype(np.int16) - C1.astype(np.int16)).mean())))


if __name__ == '__main__':
    main()