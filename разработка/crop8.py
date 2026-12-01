"""Кроп 1:1 из 16-битного PNG движка в просмотр."""
import sys
import numpy as np
from PIL import Image

p, out, box = sys.argv[1], sys.argv[2], [int(v) for v in sys.argv[3].split(',')]
im = Image.open(p)
a = np.asarray(im)
if a.dtype == np.uint16:
    a = (a // 257).astype(np.uint8)
crop = Image.fromarray(a[..., :3][box[1]:box[3], box[0]:box[2]]).convert('RGB')
if len(sys.argv) > 4:                      # увеличить во сколько раз
    k = int(sys.argv[4])
    crop = crop.resize((crop.size[0] * k, crop.size[1] * k), Image.NEAREST)
crop.save(out)
print(out, crop.size)
