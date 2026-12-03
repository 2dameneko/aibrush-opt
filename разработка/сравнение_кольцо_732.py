# -*- coding: utf-8 -*-
"""сравнение_кольцо_732.py — три листа 732 в один ряд: как было / пост-чистка / правило движка.

Колонки (один и тот же кроп, один и тот же кадр 3843×2880):
  1. лист ДО правила (03.12, движок без «светлого кольца»), как есть;
  2. тот же лист ПРОШЕДШИЙ пост-чистку `убрать_точки.py` (то, что ушло в PSD 03.12 ночью);
  3. лист ПОСЛЕ включения правила в движок (04.12), БЕЗ всякой пост-чистки.

    python -X utf8 сравнение_кольцо_732.py                 # все три пресета, лицо + глаз
    python -X utf8 сравнение_кольцо_732.py --пресеты b085_p20
"""
import argparse
import os

from PIL import Image, ImageDraw, ImageFont

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
ДО = os.path.join(ЗДЕСЬ, 'out', '_пресеты_732_h2880')
ДО = os.path.join(ЗДЕСЬ, 'out', '_пресеты_732_h2880')
ЧИСТО = r'D:\Neural\log\!Ready\04 Karyl\701-750\732\airbrush\4k\for_blend\чистые_итог'  # --чисто
НОВОЕ = os.path.join(ЗДЕСЬ, 'out', '_пресеты_732_h2880_кольцо')
ПОСЛЕ = os.path.join(ЗДЕСЬ, 'out', '_пресеты_732_h2880_кольцо')
OUT = os.path.join(ПОСЛЕ, '_сравнение')

КРОПЫ = dict(лицо=(2500, 700, 3700, 1900), второй_глаз=(3000, 1350, 3650, 2000))
МЕТКИ = ('было — лист без правила', 'тот же лист + пост-чистка', 'правило в движке, лист как есть')
ШРИФТ = r'C:\Windows\Fonts\arialbd.ttf'
if not os.path.exists(ШРИФТ):
    ШРИФТ = r'C:\Windows\Fonts\arial.ttf'
Ш = ImageFont.truetype(ШРИФТ, 20)


def подпись(полотно, х, у, текст):
    d = ImageDraw.Draw(полотно)
    d.rectangle([х, у, х + d.textlength(текст, font=Ш) + 10, у + 30], fill=(0, 0, 0))
    d.text((х + 5, у + 3), текст, font=Ш, fill=(255, 255, 255))


def ряд(источники, рамка, путь):
    куски = [Image.open(п).convert('RGB').crop(рамка) for п in источники]
    w, h = куски[0].size
    полотно = Image.new('RGB', (w * 3 + 20, h + 40), (24, 24, 24))
    for i, к in enumerate(куски):
        полотно.paste(к, (i * (w + 10) + 5, 36))
        подпись(полотно, i * (w + 10) + 5, 4, МЕТКИ[i])
    полотно.save(путь, quality=92)
    return путь


def главное():
    а = argparse.ArgumentParser()
    а.add_argument('--пресеты', nargs='+', default=['b085_p20', 'b057_p28', 'b040_p40'])
    а.add_argument('--кропы', nargs='+', default=list(КРОПЫ))
    а.add_argument('--до', default=ДО, help='каталог листов ДО правила (<пресет>/copy_flat.png)')
    а.add_argument('--чисто', default=ЧИСТО,
                   help='каталог листов ПОСЛЕ пост-чистки (<пресет>_copy_flat.png)')
    а.add_argument('--после', default=ПОСЛЕ, help='каталог листов под правилом')
    о = а.parse_args()
    колонки = ((о.до, '%s/copy_flat.png'), (о.чисто, '%s_copy_flat.png'),
               (о.после, '%s/copy_flat.png'))
    os.makedirs(OUT, exist_ok=True)
    for пресет in о.пресеты:
        источники = [os.path.join(кат, имя % пресет).replace('/', os.sep)
                     for кат, имя in колонки]
        for ф in источники:
            if not os.path.exists(ф):
                raise SystemExit('нет листа: %s' % ф)
        for имя_кропа in о.кропы:
            путь = ряд(источники, КРОПЫ[имя_кропа],
                       os.path.join(OUT, '%s_%s.jpg' % (пресет, имя_кропа)))
            print(пресет, имя_кропа, '→', путь)


if __name__ == '__main__':
    главное()
