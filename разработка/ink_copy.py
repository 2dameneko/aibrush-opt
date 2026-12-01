"""Готовая картина/кадр -> манга-тушь движком aibrushmanga (manga): без ручной разметки.

План (решён до кода, как советует README движка):
  1. линии — XDoG по оригиналу (prep.xdog_lines): контуры фигур и стволов, тонкие линии perom maru,
     пожёстче — g_pen; лишное короткое выкидывается min_len_px;
  2. чёрное — только то, что правда чёрное (darkness > 0.78), заливкой: лицо и снег остаются бумагой;
  3. полутона — screentone по областям (trace.area_tones): уровень по медиане darkness каждой замкнутой
     области, внутри тень на ступень темнее и «задиры» до бумаги на светах;
  4. светлое (снег, небо, лицо) — бумага: tone только там, где darkness выше порога;
  5. рамка панели.

Запуск:
  python ink_copy.py --src КАРТИНА.png --out ПАПКА [--w 1400] [--lpi 38] [--no-tone]
"""
import argparse
import os
import sys
import time

import numpy as np
from PIL import Image
from scipy import ndimage as nd

MANGA = os.environ.get('AIBRUSH_MANGA', r'E:\Neural\aibrush-study\aibrushmanga')
sys.path.insert(0, MANGA)
from manga import Sheet, tone, trace, prep, effects  # noqa: E402


def load8(path):
    """Любой PNG/TIFF (в т.ч. 16 бит) -> RGB PIL в 8 бит."""
    im = Image.open(path)
    a = np.asarray(im)
    if a.dtype == np.uint16:
        a = (a // 257).astype(np.uint8)
    elif a.dtype != np.uint8:
        a = np.clip(a, 0, 255).astype(np.uint8)
    return Image.fromarray(a[..., :3])


def long_components(m, min_diag=40):
    lab, n = nd.label(m)
    out = np.zeros_like(m)
    for k, sl in enumerate(nd.find_objects(lab), 1):
        if max(sl[0].stop - sl[0].start, sl[1].stop - sl[1].start) >= min_diag:
            piece = lab[sl] == k
            if max(piece.shape) >= min_diag:
                out[sl] |= piece
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--w', type=int, default=1400, help='ширина листа в px (base)')
    ap.add_argument('--ppm', type=float, default=8.0)
    ap.add_argument('--lpi', type=float, default=38.0)
    ap.add_argument('--edge', type=float, default=0.55, help='порог XDoG-линий')
    ap.add_argument('--black', type=float, default=0.80, help='порог сплошной черни')
    ap.add_argument('--paper', type=float, default=0.22, help='darkness ниже — бумага, тон не кладётся')
    ap.add_argument('--no-tone', action='store_true')
    ap.add_argument('--seed', type=int, default=3)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    t0 = time.time()

    src8 = os.path.join(a.out, 'src8.png')
    im = load8(a.src)
    h = int(round(a.w * im.size[1] / im.size[0]))
    im.resize((a.w, h), Image.LANCZOS).save(src8)

    W, H = a.w, h
    sh = Sheet(W, H, px_per_mm=a.ppm, journal=os.path.join(a.out, 'page.jsonl'), seed=a.seed)
    rgb = prep.load(src8, W, H)

    # 1. линии-контуры с оригинала
    ink_map = prep.xdog_lines(rgb, sigma=1.1, k=1.5, p=16.0, eps=-0.005, phi=70.0, tidy=14)
    lines = nd.binary_closing(ink_map > a.edge, iterations=1)
    lines = long_components(lines, min_diag=max(40, W // 30))
    fine = nd.binary_closing(ink_map > max(0.35, a.edge - 0.18), iterations=1)
    fine = long_components(fine, min_diag=max(60, W // 22)) & ~nd.binary_dilation(lines, iterations=1)

    dark = prep.darkness(rgb, blur=1.2, mode='value', mix=0.35)

    # 2. тон по областям (скринтон как вырезанный ножом по областям). Светлое (снег, небо, лицо) — бумага:
    #    область с медианой светлоты выше порога тон не получает совсем.
    barrier = nd.binary_dilation(lines, iterations=2)
    if not a.no_tone:
        levels = trace.area_tones(dark, barrier=barrier, min_area=400)
        paper = nd.gaussian_filter(dark, 8) < a.paper
        levels = np.where(paper, 0.0, levels)
        keep = nd.binary_dilation(levels > 0.05, iterations=1) & ~nd.binary_dilation(lines, iterations=1)
        tone(sh, mask=keep, level=levels, lpi=a.lpi, kind='dot', angle=45.0, seed=a.seed)
        print(f'  тон: {(keep).mean():.1%} листа', flush=True)

    # 3. сплошная чернь: только по-настоящему тёмное, и только кусками приличного размера
    blacks = long_components(dark > a.black, min_diag=max(18, W // 70))
    blacks &= ~nd.binary_dilation(lines, iterations=1)
    n_fill = sh.fill(blacks)
    print(f'  чернь: {blacks.mean():.2%} листа', flush=True)

    # 4. перо: толстые контуры g_pen, тонкие maru
    n1, beta = trace.ink_line_art(sh, lines, pens=('maru', 'g_pen'), split_mm=0.25, min_len_px=25,
                                  beta_px=3.0, weight=1.25, min_px=1.3, even=0.55, seed=a.seed + 1)
    n2, _ = trace.ink_line_art(sh, fine, pens=('maru', 'maru'), min_len_px=40, beta_px=99,
                               weight=0.55, min_px=1.1, even=0.85, seed=a.seed + 2)
    print(f'  линии: {n1} тяжёлых, {n2} тонких', flush=True)

    # 5. рамка панели
    m = max(20, W // 40)
    effects.border(sh, [(m, m), (W - m, m), (W - m, H - m), (m, H - m)], 1.0)

    sh.png(os.path.join(a.out, 'ink.png'))
    sh.png(os.path.join(a.out, 'ink_bw.png'), bw=True)
    sh.close()
    print(f'итого {time.time() - t0:.0f} с · штрихов {sh.stats["strokes"]} → {a.out}', flush=True)


if __name__ == '__main__':
    main()
