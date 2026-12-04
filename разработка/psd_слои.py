# -*- coding: utf-8 -*-
"""psd_слои.py — карта глубин → три слоя по глубине → PSD с сохранением слоёв.

Продолжение `слои_по_глубине.py`: тот же painter's algorithm (низ — грубая живопись,
середина и верх — альфа-переходы по эквалайзованной глубине), но на выходе боевой PSD,
каким он вышел для 732 (732_for_blend_final.psd):

    1_coarse · 2_mid (альфа) · 3_fine (альфа) · depth_map (скрытый слой сверху)

Пороги масок — перцентили глубины (эквалайз), поэтому абсолютная яркость карты не важна
и каждый слой получает примерно треть кадра. PSD собирается photocraft-cli: он единственный
сохраняет слои (PNG/TIFF уплощают), слои кладутся file.placeEmbedded, скрытие —
layer.setProps по id из `info` вторым заходом.

    python -X utf8 psd_слои.py --лист-грубый out\\_пресеты_517\\b085_p20 \
        --лист-средний out\\_пресеты_517\\b057_p28 --лист-детальный out\\_пресеты_517\\b040_p40 \
        --глубина depthmap-0000.png --out 517_for_blend.psd

Листы — каталоги прогонов конвейера (берётся copy_flat.png — плоский вид без света, как
в 732) или готовые PNG. Глубина — любой PNG/JPG, в том числе 16-битная и другого размера:
нормализуется по перцентилям и приводится к размеру листа.
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
ПC = r'C:\Program Files\ArtCraft\PhotoCraft\photocraft-cli.exe'


def лист(путь_или_каталог, имя='copy_flat.png'):
    """Каталог прогона → нужный лист; путь к файлу проходит как есть."""
    if os.path.isdir(путь_или_каталог):
        п = os.path.join(путь_или_каталог, имя)
        if not os.path.exists(п):
            sys.exit('нет %s' % п)
        return п
    if not os.path.exists(путь_или_каталог):
        sys.exit('нет листа: %s' % путь_или_каталог)
    return путь_или_каталог


def глубина_к_листу(путь, размер, выход):
    """Любая карта глубин → 8-бит L того же размера, что лист.

    16-битные карты (MiDaS и т. п.) кладут значения в диапазон far beyond 255:
    convert('L') по ним дал бы чёрный квадрат, поэтому нормализация по перцентилям
    0.5/99.5 (выбросы по краям карты).
    """
    im = Image.open(путь)
    a = np.asarray(im)
    print('глубина: %s %s %s' % (im.size, im.mode, a.dtype))
    if a.dtype != np.uint8:
        н, в = np.percentile(a, [0.5, 99.5])
        a = np.clip((a.astype(np.float32) - н) / max(1e-6, в - н) * 255.0, 0, 255)
    if a.ndim == 3:
        a = a[..., :3] @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    out = Image.fromarray(np.rint(a).astype(np.uint8), 'L')
    if out.size != размер:
        print('  глубина %s → %s (размер листа)' % (out.size, размер))
        out = out.resize(размер, Image.LANCZOS)
    out.save(выход, compress_level=6)
    return выход


def слои(грубый, средний, детальный, глубина, каталог):
    """Три PNG-слоя (у среднего/детального — альфа) + композит-проверка сборки."""
    Т_НИЗ = (0.25, 0.41)    # переход грубого к среднему, по квантилям глубины
    Т_ВЕРХ = (0.59, 0.75)   # перехода среднего к детальному

    def гладкий(x, a, b):
        t = np.clip((x - a) / (b - a), 0.0, 1.0)
        return t * t * (3.0 - 2.0 * t)

    г = np.asarray(Image.open(глубина).convert('L'), dtype=np.uint8)
    р = Image.open(грубый).size
    if г.shape[:2][::-1] != р:
        sys.exit('глубина %s, а лист %s' % (г.shape[:2][::-1], р))
    гист = np.bincount(г.ravel(), minlength=256).astype(np.float64)
    t = (np.cumsum(гист) / г.size).astype(np.float32)[г]   # эквалайз карты
    мс = (гладкий(t, *Т_НИЗ) * 255.0 + 0.5).astype(np.uint8)
    мд = (гладкий(t, *Т_ВЕРХ) * 255.0 + 0.5).astype(np.uint8)

    пути = {}
    for имя, файл, маска in (('1_coarse.png', грубый, None),
                             ('2_mid.png', средний, мс),
                             ('3_fine.png', детальный, мд)):
        rgb = np.asarray(Image.open(файл).convert('RGB'), dtype=np.uint8)
        if rgb.shape[:2][::-1] != р:
            sys.exit('%s: %s, а базовый лист %s' % (имя, rgb.shape[:2][::-1], р))
        out = np.dstack([rgb, маска]) if маска is not None else rgb
        п = os.path.join(каталог, имя)
        Image.fromarray(out, 'RGBA' if маска is not None else 'RGB').save(п, compress_level=6)
        пути[имя] = п

    a2 = мс.astype(np.float32)[..., None] / 255.0
    a3 = мд.astype(np.float32)[..., None] / 255.0
    C1 = np.asarray(Image.open(грубый).convert('RGB'), np.float32)
    C2 = np.asarray(Image.open(средний).convert('RGB'), np.float32)
    C3 = np.asarray(Image.open(детальный).convert('RGB'), np.float32)
    C = np.clip(a3 * C3 + (1 - a3) * (a2 * C2 + (1 - a2) * C1) + 0.5, 0, 255).astype(np.uint8)
    композит = os.path.join(каталог, 'композит.png')
    Image.fromarray(C).save(композит, compress_level=6)
    print('слои: средний покрыто %.1f %% кадра, детальный %.1f %% (альфа > 127)'
          % (100.0 * (мс > 127).mean(), 100.0 * (мд > 127).mean()))
    print('композит: средн|Δ| к детальному %.2f, к грубому %.2f'
          % (float(np.abs(C.astype(int) - C3.astype(int)).mean()),
             float(np.abs(C.astype(int) - C1.astype(int)).mean())))
    return пути, композит


def cli(арг):
    р = subprocess.run([ПC] + арг, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if р.returncode:
        print('STDERR:', (р.stderr or '')[-1200:])
    return р


def найти_слой(узел, имя):
    """Рекурсивно по дереву `info` — id слоя с нужным именем."""
    if isinstance(узел, dict):
        if узел.get('name') == имя and 'id' in узел:
            return узел['id']
        for з in узел.values():
            н = найти_слой(з, имя)
            if н is not None:
                return н
    elif isinstance(узел, list):
        for з in узел:
            н = найти_слой(з, имя)
            if н is not None:
                return н
    return None


def psd(грубый, средний, детальный, глубина, out, временный):
    """photocraft-cli: открыть грубый, положить остальные три, скрыть глубину."""
    if not os.path.exists(ПC):
        sys.exit('нет photocraft-cli: %s' % ПC)
    кл = lambda п: json.dumps({'path': п, 'fit': False, 'scale': 100,
                               'smartObject': False}, ensure_ascii=False)
    черновик = os.path.join(временный, '_psd_draft.psd')
    а = ['run', грубый,
         '--cmd', 'file.placeEmbedded', '--params', кл(средний),
         '--cmd', 'file.placeEmbedded', '--params', кл(детальный),
         '--cmd', 'file.placeEmbedded', '--params', кл(глубина),
         '--out', черновик]
    р = cli(а)
    if р.returncode:
        sys.exit('сборка слоёв не удалась')
    р = cli(['info', черновик])
    if р.returncode:
        sys.exit('info не-read')
    # placeEmbedded называет слой именем файла БЕЗ расширения; открытый файл — Background
    дерево = json.loads(р.stdout)
    базовое = os.path.splitext(os.path.basename(глубина))[0]
    id_глубины = найти_слой(дерево, базовое)
    if id_глубины is None:
        sys.exit('слой глубины (%s) не найден в дереве' % базовое)
    idфона = найти_слой(дерево, 'Background')
    а = ['run', черновик]
    if idфона is not None:   # нижний слой — он же открытый файл; назовём его как в 732
        а += ['--cmd', 'layer.setProps',
              '--params', json.dumps({'layer': idфона, 'name': '1_coarse'})]
    а += ['--cmd', 'layer.setProps',
          '--params', json.dumps({'layer': id_глубины, 'visible': False}),
          '--out', out]
    р = cli(а)
    if р.returncode:
        sys.exit('скрытие глубины не удалось')
    os.remove(черновик)
    return out


def главное():
    а = argparse.ArgumentParser()
    а.add_argument('--лист-грубый', required=True)
    а.add_argument('--лист-средний', required=True)
    а.add_argument('--лист-детальный', required=True)
    а.add_argument('--глубина', required=True)
    а.add_argument('--out', required=True, help='куда писать PSD')
    а.add_argument('--плоский', default='copy_flat.png',
                   help='имя листа в каталоге прогона (copy_flat.png = без света, как в 732)')
    о = а.parse_args()

    грубый = лист(о.лист_грубый, о.плоский)
    средний = лист(о.лист_средний, о.плоский)
    детальный = лист(о.лист_детальный, о.плоский)
    out = os.path.abspath(о.out)
    каталог = os.path.join(os.path.dirname(out), 'слои')
    os.makedirs(каталог, exist_ok=True)

    размер = Image.open(грубый).size
    print('лист', размер)
    г = глубина_к_листу(о.глубина, размер, os.path.join(каталог, 'depth_map.png'))
    пути, _ = слои(грубый, средний, детальный, г, каталог)
    psd(пути['1_coarse.png'], пути['2_mid.png'], пути['3_fine.png'], г,
        out, каталог)
    print('psd:', out)
    return 0


if __name__ == '__main__':
    sys.exit(главное())
