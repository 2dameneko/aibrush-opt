"""Лист «наша картина | тушью | маслом» одним PNG рядом с оригиналом."""
import sys
import numpy as np
from PIL import Image, ImageDraw


def to8(p):
    im = Image.open(p)
    a = np.asarray(im)
    if a.dtype == np.uint16:
        a = (a // 257).astype(np.uint8)
    elif a.dtype != np.uint8:
        a = np.clip(a, 0, 255).astype(np.uint8)
    return Image.fromarray(a[..., :3]).convert('RGB')


def main(out, h, *paths):
    H = 640
    ims = []
    for p in paths:
        im = to8(p)
        k = H / im.size[1]
        ims.append(im.resize((int(im.size[0] * k), H), Image.LANCZOS))
    gap, cap = 14, 26
    W = sum(i.size[0] for i in ims) + gap * (len(ims) - 1)
    sheet = Image.new('RGB', (W, H + cap), (250, 249, 245))
    d = ImageDraw.Draw(sheet)
    x = 0
    for im, p in zip(ims, paths):
        sheet.paste(im, (x, cap))
        d.text((x + 4, 6), p.split('\\')[-2][:48], fill=(30, 30, 30))
        x += im.size[0] + gap
    sheet.save(out)
    print(out, sheet.size)


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]), *sys.argv[3:])
