# -*- coding: utf-8 -*-
"""Заглушка конвейера для тестов API: не красит, а делает вид.

Пишает copy.png/copy_flat.png, печатает те же строки прогресса, что paint_bands/paint_copy2,
заводит полоса_N.jsonl — воркер проверяет прогресс по ним. Скорость: STUB_SECS секунд на
полосу/этап (по умолчанию 0.15).
"""
import argparse
import os
import time

ap = argparse.ArgumentParser()
ap.add_argument('--src', required=True)
ap.add_argument('--out', required=True)
ap.add_argument('--side', type=int, default=1400)
ap.add_argument('--seed', type=int, default=11)
ap.add_argument('--stages', default='1234')
ap.add_argument('--fast', action='store_true')
ap.add_argument('--cores', type=int, default=1)
ap.add_argument('--без-нативных', action='store_true')
ap.add_argument('--плотность', type=float, default=1.0)
ap.add_argument('--кисть', type=float, default=1.0)
ap.add_argument('--порядок', default='черед')
ap.add_argument('--полос-обхода', type=int, default=8)
ap.add_argument('--пул-кистей', type=int, default=None)
ap.add_argument('--поставщик', choices=('лист', 'вектор'), default='лист')
ap.add_argument('--грунт', default='214,206,193')
ap.add_argument('--без-обзора', dest='обзор', action='store_false')
ap.add_argument('--полосы', type=int, default=1)
ap.add_argument('--работников', type=int, default=0)
ap.add_argument('--ось', default='y')
ap.add_argument('--гало', type=int, default=120)
ap.add_argument('--переход', type=int, default=0)
ap.add_argument('--без-журнала', action='store_true')
a = ap.parse_args()

from PIL import Image

Спать = float(os.environ.get('STUB_SECS', '0.15'))
os.makedirs(a.out, exist_ok=True)
лист = ('лист %dx%d · полос %d по %s · гало %d px' % (a.side, a.side, max(1, a.полосы),
                                                      a.ось, a.гало))
if a.полосы > 1:
    print(лист, flush=True)
for i, н in enumerate(c for c in a.stages if c in '1234'):
    for п in range(max(1, a.полосы)):
        if a.полосы > 1 and not a.без_журнала:
            open(os.path.join(a.out, 'полоса_%d.jsonl' % п), 'w').close()
        time.sleep(Спать)
    if a.полосы > 1:
        print('  полоса %d: 1 с' % i, flush=True)
    else:
        print('  этап %s paint: 1 с' % н, flush=True)
красный = (170, 40, 40) if a.кисть else (40, 40, 170)
Image.new('RGB', (64, 64), красный).save(os.path.join(a.out, 'copy.png'))
Image.new('RGB', (64, 64), (40, 170, 40)).save(os.path.join(a.out, 'copy_flat.png'))
if a.обзор:
    Image.new('RGB', (32, 32), (90, 90, 90)).save(os.path.join(a.out, 'обзор.png'))
print('итого 1 с → %s' % a.out, flush=True)
