# -*- coding: utf-8 -*-
"""Диагностика BLAS-порядка на НАСТОЯЩИХ снятых вызовах `_валик_бока`.

Что делает:
 1. проигрывает все 450 снятых вызовов оригиналом `укладка._валик_бока` с перехватчиком
    на `np.convolve` (записывает (a, v, mode, результат) каждого реального свёрточного
    вызова и его адресное выравнивание);
 2. считает эффективное окно nк = min(len(a), len(v)) и делит вызовы на ≤15 (малая ветка
    numpy / последовательный ddot) и >15 (FMA-блоки OpenBLAS);
 3. сверяет ПОБИТОВО по каждому снятому окну две модели:
      • seq   — последовательная mul+add (то, что сейчас умеет ядро Rust);
      • oblas — порядок OpenBLAS 0.3.29 Haswell ddot (16-элементные FMA-блоки
                4 накопителя × 4 lanes, свёртка T/U/V/W, последовательный mul+add хвост);
 4. печатает, на скольких вызовах из 176 «окно > 15» oblas-модель даёт 0 расхождений.

Запуск (только чтение, движок/native.py не трогает):
  PYTHONPATH=движок;windll_patch python -X utf8 probe_blas_order.py
"""
import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)
sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))

from кисть import укладка                                       # noqa: E402

родная = укладка._валик_бока

_u = ctypes.CDLL('ucrtbase')
_u.fma.restype = ctypes.c_double
_u.fma.argtypes = [ctypes.c_double] * 3
fma = _u.fma
f = np.float64


# ── модели одного окна (один выходной элемент) ────────────────────────────────
def dot_seq(x, y, n):
    """Последовательно mul+add (ветка dot_compute n1=0; = small_correlate)."""
    s = 0.0
    for i in range(n):
        s = float(s + y[i] * x[i])
    return s


def dot_oblas(x, y, n):
    """OpenBLAS 0.3.29 Haswell ddot (inc=1,1): ddot_kernel_8 + mul+add хвост.

    Блоки по 16 элементов: 4 накопителя (ymm4..7) × 4 lanes, каждый lane — FMA
    по своим элементам 16b+4k+j (b — блок, порядок b строго возрастающий).
    Свёртка: T_k[l] = A_k[l] + A_k[l+2]; U = T0+T1; V = T2+T3; W = U+V;
    dot = W[0] + W[1]; хвост i = n1..n-1: dot += y[i]*x[i] без FMA.
    """
    m = n // 16
    if m:
        acc = np.zeros((4, 4), np.float64)
        for b in range(m):
            base = 16 * b
            for k in range(4):
                for j in range(4):
                    i = base + 4 * k + j
                    acc[k, j] = fma(x[i], y[i], acc[k, j])
        T = np.empty((4, 2), np.float64)
        for k in range(4):
            T[k, 0] = acc[k, 0] + acc[k, 2]
            T[k, 1] = acc[k, 1] + acc[k, 3]
        U = T[0] + T[1]
        V = T[2] + T[3]
        W = U + V
        d = float(W[0] + W[1])
    else:
        d = 0.0
    for i in range(16 * m, n):
        d = float(d + y[i] * x[i])
    return d


# ── эмуляция _pyarray_correlate (multiarraymodule.c) с данной моделью окна ────
def correlate_emul(a, v, mode, dot):
    a = np.asarray(a, np.float64)
    v = np.asarray(v, np.float64)
    inv = False
    if len(v) > len(a):
        a, v = v, a
        inv = True
    n1, n2 = len(a), len(v)
    if mode == 'full':
        length, n_left, n_right = n1 + n2 - 1, n2 - 1, n2 - 1
    elif mode == 'same':
        length, n_left, n_right = n1, n2 // 2, n2 - n2 // 2 - 1
    else:                                     # valid
        length, n_left, n_right = n1 - n2 + 1, 0, 0
    vf = np.ascontiguousarray(v[::-1])        # v[::-1]materialize-ится (NPY_ARRAY_DEFAULT)
    out = np.empty(length, np.float64)
    o = 0
    ncur = n2 - n_left
    p2 = n_left
    for _ in range(min(n_left, length)):      # ramp влево (полные окна короче n2)
        out[o] = dot(a[0:ncur], vf[p2:p2 + ncur], ncur)
        o += 1
        ncur += 1
        p2 -= 1
    for i in range(n1 - n2 + 1):              # средний регион (полные окна)
        out[o] = dot(a[i:i + n2], vf[0:n2], n2)
        o += 1
    p1 = n1 - n2 + 1
    for _ in range(n_right):                  # ramp вправо
        ncur -= 1
        out[o] = dot(a[p1:p1 + ncur], vf[0:ncur], ncur)
        o += 1
        p1 += 1
    return out[::-1] if inv else out


def bits(a, b):
    return a.shape == b.shape and np.array_equal(np.asarray(a).view(np.uint64),
                                                 np.asarray(b).view(np.uint64))


# ── перехват реальных np.convolve во время проигрывания снимка ─────────────────
снят = []
всё = []
настоящий = np.convolve


def перехватчик(a, v, mode='full'):
    out = настоящий(a, v, mode)
    a = np.asarray(a, np.float64)
    v = np.asarray(v, np.float64)
    снят.append((np.array(a, copy=True), np.array(v, copy=True), str(mode),
                 np.array(out, copy=True),
                 a.ctypes.data % 64, v.ctypes.data % 64))
    return out


np.convolve = перехватчик

СНИМОК = os.path.join(ЗДЕСЬ, 'out', 'stroke_tail_dump.npz')
данные = np.load(СНИМОК)

класс = {}
окна = []          # (номер вызова, nк, len(a), mode)
снимок_встал = 0
i = 0
while 'в.D_%d' % i in данные:
    до = np.ascontiguousarray(данные['в.D_%d' % i], np.float64)
    p = np.ascontiguousarray(данные['в.p_%d' % i], np.float64)
    расп = np.ascontiguousarray(данные['в.расп_%d' % i], np.float64)
    Вых = np.ascontiguousarray(данные['в.Вых_%d' % i], np.float64)
    Hг = np.ascontiguousarray(данные['в.Hг_%d' % i], np.float64)
    неровн = np.ascontiguousarray(данные['в.неровн_%d' % i], np.float64)
    i0 = np.ascontiguousarray(данные['в.i0_%d' % i], np.int64)
    i1 = np.ascontiguousarray(данные['в.i1_%d' % i], np.int64)
    f0 = np.ascontiguousarray(данные['в.f0_%d' % i], np.float64)
    f1 = np.ascontiguousarray(данные['в.f1_%d' % i], np.float64)
    m = данные['в.meta_%d' % i]

    class С:
        nm, nr = int(m[0]), int(m[1])

    class К:
        форма = 'плоская' if m[2] else 'круглая'
        остриё = float(m[3])

    снят.clear()
    эт = родная(до.copy(), С(), К(), p, расп, Вых, Hг, неровн, i0, i1, f0, f1,
                float(m[5]), float(m[6]), float(m[7]), bool(m[8]))
    if bits(эт, данные['в.out_%d' % i]):
        снимок_встал += 1
    for (a_, v_, mode_, out_, ax, vx) in снят:
        нк = min(len(a_), len(v_))
        окна.append((i, нк, len(a_), mode_))
        всё.append((i, a_, v_, mode_, out_))
    i += 1
np.convolve = настоящий

большие = [w for w in окна if w[1] > 15]
малые = [w for w in окна if w[1] <= 15]
вызовы_большие = {w[0] for w in большие}
окна_уникс = sorted({w[1] for w in окна})
print('всего вызовов проиграно: %d (снимок воспроизводится: %d)' % (i, снимок_встал))
print('свёрточных окон: %d · окно > 15: %d · окно ≤ 15: %d' % (len(окна), len(большие), len(малые)))
print('вызовов с окном > 15: %d' % len(вызовы_большие))
print('уникальные окна: min=%d max=%d · все: %s'
      % (окна_уникс[0], окна_уникс[-1], окна_уникс))

плохо_seq = плохо_ob = 0
плохо_seq_малые = []
плохо_ob_лист = []
for (c, a_, v_, mode_, out_) in всё:
    нк = min(len(a_), len(v_))
    s = bits(correlate_emul(a_, v_, mode_, dot_seq), out_)
    o = bits(correlate_emul(a_, v_, mode_, dot_oblas), out_)
    if not s:
        плохо_seq += 1
        if нк <= 15:
            плохо_seq_малые.append((c, нк, mode_))
    if not o:
        плохо_ob += 1
        плохо_ob_лист.append((c, нк, mode_, len(a_)))
print('окон, НЕ совпавших seq-моделью: %d (из них с окном ≤ 15: %s)' % (плохо_seq, плохо_seq_малые[:6]))
print('окон, НЕ совпавших oblas-моделью: %d %s' % (плохо_ob, плохо_ob_лист[:10]))
ок_больших = sum(1 for (c, a_, v_, mode_, out_) in всё
                 if min(len(a_), len(v_)) > 15
                 and bits(correlate_emul(a_, v_, mode_, dot_oblas), out_))
print('больших окон (>15): %d · побитово воспроизведено oblas-моделью: %d'
      % (len(большие), ок_больших))
