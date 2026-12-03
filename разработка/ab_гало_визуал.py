# -*- coding: utf-8 -*-
"""ab_гало_визуал.py — стыки и листы для просмотра глазами + мера видимости стыка.

Веер ab_гало.py показал главное: гало ниже 160 даёт ДРУГУЮ картину (план мазков привязан
к кропу полосы, а не к листу), поэтому сравнивать листы через |Δ| бессмысленно — красным
зальётся всё. Смотреть нужно две вещи:

  1) есть ли видимый шов: мера «перепад на стыке / обычный перепад в этом месте».
     Считается по колонкам: |I[:,x] − I[:,x−1]| усреднённое по высоте, делённое на медиану
     того же по окну ±100 px. ≤ 1,5 — шва не видно (у эталона 0.950 SSIM стыка).
  2) как выглядит сама живопись: полный лист 1400 px и куски 1:1.

    python -X utf8 ab_гало_визуал.py            # все h_*_48
    python -X utf8 ab_гало_визуал.py --гало 120 96 80
"""
import argparse
import glob
import os
import re

import numpy as np
from PIL import Image, ImageDraw

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
АРТ = os.path.join(ЗДЕСЬ, 'out', '_coord')
ВЫХ = os.path.join(АРТ, 'гало_визуал')
КРОП_Ш = 200
КРОП_В = 500
СДВИГ_У = 900
УВЕЛ = 2


def каталоги(переход):
    рез = []
    for п in glob.glob(os.path.join(АРТ, 'h_*_%d' % переход)):
        м = re.match(r'h_(\d+)_%d$' % переход, os.path.basename(п))
        if м and os.path.exists(os.path.join(п, 'copy.png')):
            рез.append((int(м.group(1)), п))
    return sorted(рез)


def подпись(пан, текст):
    d = ImageDraw.Draw(пан)
    d.rectangle([0, пан.height - 16, пан.width, пан.height], fill=(0, 0, 0))
    d.text((4, пан.height - 14), текст, fill=(255, 255, 0))


def стопка(кадры, путь):
    ширина = max(к.width for _, к in кадры) * УВЕЛ
    высота = sum(к.height for _, к in кадры) * УВЕЛ
    пан = Image.new('RGB', (ширина, высота), (24, 24, 24))
    y = 0
    for текст, к in кадры:
        к = к.resize((к.width * УВЕЛ, к.height * УВЕЛ), Image.NEAREST)
        подпись(к, текст)
        пан.paste(к, (0, y))
        y += к.height
    пан.save(путь)


def перепад_на_стыке(а, x, окно=100):
    """|Δ| между соседними колонками на стыке, делённый на обычный перепад рядом."""
    A = np.asarray(а, dtype=np.float32)
    h, w = A.shape[:2]
    x = int(min(max(x, 1), w - 1))
    кол = np.abs(A[:, x, :] - A[:, x - 1, :]).mean(axis=(0, 1))
    ло, пр = max(1, x - окно), min(w - 1, x + окно)
    соседи = [np.abs(A[:, i, :] - A[:, i - 1, :]).mean(axis=(0, 1))
              for i in range(ло, пр) if i != x]
    if not соседи:
        return float('nan')
    медиана = float(np.median(соседи))
    return float(кол / медиана) if медиана > 1e-9 else float('nan')


def main():
    а = argparse.ArgumentParser()
    а.add_argument('--переход', type=int, default=48)
    а.add_argument('--гало', type=int, nargs='*', default=None)
    а.add_argument('--полосы', type=int, default=14)
    а.add_argument('--side', type=int, default=2800)
    о = а.parse_args()
    os.makedirs(ВЫХ, exist_ok=True)
    кат = каталоги(о.переход)
    if о.гало:
        кат = [(h, п) for h, п in кат if h in о.гало]
    if not кат:
        raise SystemExit('нет каталогов h_*_%d с copy.png' % о.переход)
    ширина_полосы = -(-о.side // о.полосы)
    стыки = [i * ширина_полосы for i in range(1, о.полосы)]

    свод = []
    for h, п in кат:
        im = Image.open(os.path.join(п, 'copy.png')).convert('RGB')
        к = 1400.0 / im.width
        im.resize((1400, max(1, int(round(im.height * к)))), Image.LANCZOS) \
            .save(os.path.join(ВЫХ, 'лист_%d.png' % h))
        A = np.asarray(im, dtype=np.float32)
        ratios = [перепад_на_стыке(A, x) for x in стыки]
        свод.append((h, ratios, im.size))
        print('гало %3d: стык макс %.2f · средний %.2f · худший стык x=%d · лист %s' % (
            h, max(ratios), sum(ratios) / len(ratios),
            стыки[int(np.argmax(ratios))], im.size), flush=True)

    for x in стыки:
        кадры, gif = [], []
        for h, п in кат:
            im = Image.open(os.path.join(п, 'copy.png')).convert('RGB')
            к = im.crop((max(0, x - КРОП_Ш // 2), СДВИГ_У,
                         x + КРОП_Ш // 2, СДВИГ_У + КРОП_В))
            кадры.append(('h=%d  x=%d' % (h, x), к))
            gif.append(к)
        стопка(кадры, os.path.join(ВЫХ, 'шов_%04d.png' % x))
        gif = gif + gif[-2:0:-1]
        gif = [к.resize((к.width * УВЕЛ, к.height * УВЕЛ), Image.NEAREST) for к in gif]
        gif[0].save(os.path.join(ВЫХ, 'шов_%04d.gif' % x), save_all=True,
                    append_images=gif[1:], duration=700, loop=0)

    with open(os.path.join(ВЫХ, '_сводка.txt'), 'w', encoding='utf-8') as ф:
        ф.write('мера: перепад на стыке / обычный перепад рядом; <=1.5 — шва не видно\n')
        ф.write('гало · макс · средний · по стыкам\n')
        for h, r, разм in свод:
            ф.write('%4d · %.2f · %.2f · %s\n' % (
                h, max(r), sum(r) / len(r), ' '.join('%.2f' % v for v in r)))
    print('\nготово: %s' % ВЫХ)


if __name__ == '__main__':
    main()