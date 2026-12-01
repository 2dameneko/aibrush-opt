"""Превью 16-битного PNG движка в 8-битный jpg для просмотра (и лист «оригинал | копия»)."""
import sys
import numpy as np
from PIL import Image


def to8(path):
    im = Image.open(path)
    a = np.asarray(im)
    if a.dtype == np.uint16:
        a = (a // 257).astype(np.uint8)
    elif a.dtype != np.uint8:
        a = np.clip(a, 0, 255).astype(np.uint8)
    return Image.fromarray(a[..., :3]).convert('RGB')


if __name__ == '__main__':
    src, dst = sys.argv[1], sys.argv[2]
    side = int(sys.argv[3]) if len(sys.argv) > 3 else 1100
    im = to8(src)
    if max(im.size) > side:
        k = side / max(im.size)
        im = im.resize((int(im.size[0] * k), int(im.size[1] * k)), Image.LANCZOS)
    im.save(dst, quality=92)
    print(dst, im.size)
