# -*- coding: utf-8 -*-
"""R2 · гейт G1: ядро `stroke_tail_gm_a`/`_b`/`_c` против python-стадий, побитово.

Юнит-сверка БЕЗ боёвки: случайные кадры `(bh, bw)` прогоняются (а) родными
стадиями `кисть/укладка.py` (`покрытие_от` + `_рядом_с_плёнкой`, `_рельеф_плёнки`,
`_оплыть`/`_стекает`) и (б) ядром из ПРИВАТНОЙ сборки kistbox (общую dll не трогаем,
её держат прогоны координатора), и сверяются ПОБАЙТОВО (`tobytes()`). Ядро сверяется
с той же обвязкой, что и в бою (`r2_tail._звено_а`/`_звено_б`): множитель
«краски столько же» считает numpy.

    python -X utf8 r2_units.py [число_случаев] [путь к dll]

Кадры — реальные диапазоны (плёнка 0..десятки px, тау 0.05..1e3, густо/мутность из
`Ч.`), включая нули, разреженный след, значения ровно у порога гильотины и ровно на
границе `Aо > 0.02`.
"""
import ctypes
import os
import sys

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
РЗ = os.path.abspath(os.path.join(ЗДЕСЬ, '..', '..'))
sys.path.insert(0, РЗ)

import numpy as np                                        # noqa: E402

DLL = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
    r'C:\Users\lekhin\AppData\Local\Temp\opencode\kistbox-r2\release', 'kistbox.dll')
Н = int(sys.argv[1]) if len(sys.argv) > 1 else 200

б = ctypes.CDLL(DLL)
void, size, dbl, int_ = (ctypes.c_void_p, ctypes.c_size_t, ctypes.c_double,
                         ctypes.c_int)
б.stroke_tail_gm_a.argtypes = [void] * 8 + [size] * 2 + [dbl] * 2 + [int_] + [void] * 4
б.stroke_tail_gm_a.restype = ctypes.c_int
б.stroke_tail_gm_b.argtypes = [void] * 2 + [size] * 2 + [dbl, int_, dbl, dbl, dbl] \
    + [size] * 2 + [int_] + [void] * 2
б.stroke_tail_gm_b.restype = ctypes.c_int
б.stroke_tail_gm_c.argtypes = [void] * 3 + [size] * 2
б.stroke_tail_gm_c.restype = ctypes.c_int

from кисть import числа as Ч                                # noqa: E402
from кисть.укладка import (_рядом_с_плёнкой, _рельеф_плёнки,  # noqa: E402
                           _оплыть, зажать)

БОР0, БОР1 = float(Ч._БОР_РАСТЁК[0]), float(Ч._БОР_РАСТЁК[1])
ВИД = tuple(float(x) for x in Ч._ВИД)
е = lambda a: a.ctypes.data                                # noqa: E731


def эталон_а(поля, Aо, тау, берёт, мяг, рвёт_плёнка=None):
    """строки хвоста: сборка полей сплота + гильотина тонкой плёнки."""
    eps = 1e-9
    V = поля[0] if рвёт_плёнка is None else рвёт_плёнка      # `рвёт.достал(поля[0])`
    ц = np.stack(поля[1:4], axis=-1) / np.maximum(поля[0], eps)[..., None]
    кас = зажать(поля[4], 0.0, 1.0)
    втир = зажать(поля[6] / np.maximum(поля[4], 1e-6), 0.0, 1.0) if берёт else None
    тро = кас if втир is None else кас * втир
    if мяг is None:
        V = np.where(_рядом_с_плёнкой(1.0 - np.exp(-np.maximum(V, 0.0) / тау) >= 0.25)
                     | (Aо > 0.02), V, 0.0)
    return V, ц, кас, тро


def ядро_а(поля, Aо, тау, берёт, мяг, рвёт_плёнка=None):
    bh, bw = поля[0].shape
    В = np.empty((bh, bw), np.float64)
    Ц = np.empty((bh, bw, 3), np.float64)
    Кас = np.empty((bh, bw), np.float64)
    Тро = np.empty((bh, bw), np.float64)
    б.stroke_tail_gm_a(*[е(поля[i]) for i in (0, 1, 2, 3, 4)],
                       е(поля[6]) if берёт is not None else None, е(Aо),
                       е(np.ascontiguousarray(рвёт_плёнка)) if рвёт_плёнка is not None
                       else None,
                       bh, bw, 1e-9, тау, 1 if мяг is not None else 0,
                       е(В), е(Ц), е(Кас), е(Тро))
    return В, Ц, Кас, Тро


def эталон_б(V, ц, hо, густо, бор, мутность, сухая):
    """строки хвоста: рельеф плёнки, затем оплыть (цвет щели правится на месте)."""
    V_р = _рельеф_плёнки(V, густо, бор)
    псевдоним = V_р is V
    if мутность < 1.0 and густо < 1.0 and not сухая:
        V = V_р = _оплыть(V, ц, hо, 1.0 - густо)
    return V, V_р, ц, псевдоним


def ядро_б(V, ц, hо, густо, бор, мутность, сухая):
    """обвязка ядра — дословно `r2_tail._звено_б`."""
    ц = np.ascontiguousarray(ц)
    В, хо = np.ascontiguousarray(V), np.ascontiguousarray(hо)
    bh, bw = В.shape
    Вр, В2 = np.empty((bh, bw), np.float64), np.empty((bh, bw), np.float64)
    текут = мутность < 1.0 and густо < 1.0 and not сухая
    код = б.stroke_tail_gm_b(е(В), е(хо), bh, bw, float(густо),
                             1 if бор is not None else 0, БОР0, БОР1, ВИД[3],
                             int(ВИД[4]), int(ВИД[5]), 1 if текут else 0, е(Вр), е(В2))
    if not текут:
        return В, (В if код & 2 else Вр), ц, bool(код & 2)
    В2 = В2 * (V.sum() / max(В2.sum(), 1e-12))
    б.stroke_tail_gm_c(е(В), е(В2), е(ц), bh, bw)
    return В2, В2, ц, bool(код & 2)


rng = np.random.default_rng(20261203)
порог = 0.2876820724517809          # значения у границы гильотины — отдельный стиль
плохо = сделано = 0
for проба in range(Н):
    bh, bw = int(rng.integers(3, 211)), int(rng.integers(3, 211))
    форма = (bh, bw)
    тау = float(rng.choice([0.05, 0.5, 1.7, 4.0, 12.0, 40.0, 1e3]))
    густо = float(rng.choice([0.0, 0.05, 0.3, 0.9, 1.0]))
    мутность = float(rng.choice([1.0, 0.52, 0.03]))
    сухая = bool(rng.integers(0, 2))
    берёт = None if rng.random() < 0.5 else object()
    # `мяг` — мягкая кисть: гильотина тонкой плёнки НЕ режет (отдельная ветка ядра)
    мяг = None if rng.random() < 0.75 else object()
    стиль = rng.random()
    if стиль < 0.2:
        V = np.zeros(форма)
    elif стиль < 0.4:
        V = (rng.random(форма) < 0.05) * rng.random(форма) * 1e-3
    elif стиль < 0.6:
        V = rng.random(форма) ** 3 * 30.0
    elif стиль < 0.8:
        V = np.full(форма, порог * тау) * (1.0 + (rng.random(форма) - 0.5) * 1e-15)
    else:                                  # след: пятна краски, вокруг ноль
        V = np.zeros(форма)
        маска = rng.random(форма) < 0.07
        V[маска] = rng.random(int(маска.sum())) ** 2 * 25.0
    поля = [V, rng.random(форма) * 30.0, rng.random(форма) * 30.0,
            rng.random(форма) * 30.0, rng.random(форма) * 1.4,
            rng.random(форма), rng.random(форма) * 1.4, rng.random(форма)]
    Aо = np.where(rng.random(форма) < 0.3, rng.random(форма), 0.0)
    if rng.random() < 0.5:
        Aо[rng.random(форма) < 0.15] = 0.02            # ровно на границе `Aо > 0.02`
    hо = rng.random(форма) ** 2 * 8.0

    рваный = None if rng.random() < 0.5 else поля[0] * rng.random(форма)   # `рвёт.достал`
    a1, a2, a3, a4 = эталон_а(поля, Aо, тау, берёт, мяг, рваный)
    b1, b2, b3, b4 = ядро_а(поля, Aо, тау, берёт, мяг, рваный)
    ош = None
    for им, х, у in (('V', a1, b1), ('ц', a2, b2), ('касание', a3, b3),
                     ('трогает', a4, b4)):
        if х.tobytes() != у.tobytes():
            ош = 'звено А: %s != (max |d| = %r, != %d пикс.)' % (
                им, float(np.abs(х - у).max()), int(np.count_nonzero(х != у)))
            break
    if ош is None:
        for бор in (None, object()):        # ранний выход рельефа и настоящий рельеф
            e1, e2, e3, псев = эталон_б(a1, a2.copy(), hо, густо, бор, мутность, сухая)
            y1, y2, y3, код = ядро_б(a1, b2.copy(), hо, густо, бор, мутность, сухая)
            for им, х, у in (('V', e1, y1), ('V_р', e2, y2), ('ц', e3, y3)):
                if np.asarray(х).tobytes() != np.asarray(у).tobytes():
                    х, у = np.asarray(х), np.asarray(у)
                    ош = 'звено Б (бор=%s): %s != (max |d| = %r, != %d пикс.)' % (
                        'None' if бор is None else 'есть', им,
                        float(np.abs(х - у).max()), int(np.count_nonzero(х != у)))
                    break
            if ош is None and код != псев:
                ош = 'звено Б (бор=%s): псевдоним V_р — ждали %r, ядро дало %r' % (
                    'None' if бор is None else 'есть', псев, код)
            if ош is not None:
                break
    if ош is not None:
        плохо += 1
        print('СЛУЧАЙ %d (%d×%d, тау=%r, густо=%r, мутность=%r, сухая=%r): %s'
              % (проба, bh, bw, тау, густо, мутность, сухая, ош), flush=True)
    else:
        сделано += 1

print('\nзвено А + звено Б (обе ветки борозд): %d/%d побитово совпало, расхождений %d'
      % (сделано, Н, плохо))
sys.exit(1 if плохо else 0)
