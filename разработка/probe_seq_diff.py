# -*- coding: utf-8 -*-
"""Оценка альтернативы (б): насколько разошлись бы D, если Rust-ядро считало
свёрточное окно ПОСЛЕДОВАТЕЛЬНОЙ mul+add суммой вместо BLAS-порядка.
Прогон `_валик_бока` по всем снятым вызовам с подменой np.convolve на
последовательную эмуляцию; сравнение финального D со снятым эталоном.
Пишет прогресс в out/seq_diff.log, итог печатает."""
import os
import sys
import time

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)
sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))

from кисть import укладка                                       # noqa: E402

родная = укладка._валик_бока
ЛОГ = os.path.join(ЗДЕСЬ, 'out', 'seq_diff.log')
лог = open(ЛОГ, 'w', encoding='utf-8')


def w(*a):
    print(*a, file=лог, flush=True)


настоящий = np.convolve


def перехват_seq(a, v, mode='full'):
    a = np.asarray(a, np.float64)
    v = np.asarray(v, np.float64)
    aa, vv = a, v
    inv = False
    if len(vv) > len(aa):
        aa, vv = vv, aa
        inv = True
    n1, n2 = len(aa), len(vv)
    if mode == 'full':
        length, n_left, n_right = n1 + n2 - 1, n2 - 1, n2 - 1
    elif mode == 'same':
        length, n_left, n_right = n1, n2 // 2, n2 - n2 // 2 - 1
    else:
        length, n_left, n_right = n1 - n2 + 1, 0, 0
    vf = np.ascontiguousarray(vv[::-1])
    av = aa.tolist()
    fv = vf.tolist()
    out = np.empty(length, np.float64)
    o = 0
    ncur = n2 - n_left
    p2 = n_left
    for _ in range(n_left):
        s = 0.0
        for t in range(ncur):
            s = s + fv[p2 + t] * av[t]
        out[o] = s
        o += 1
        ncur += 1
        p2 -= 1
    for ii in range(n1 - n2 + 1):
        s = 0.0
        for t in range(n2):
            s = s + fv[t] * av[ii + t]
        out[o] = s
        o += 1
    p1 = n1 - n2 + 1
    for _ in range(n_right):
        ncur -= 1
        s = 0.0
        for t in range(ncur):
            s = s + fv[t] * av[p1 + t]
        out[o] = s
        o += 1
        p1 += 1
    if inv:
        out = out[::-1]
    return np.ascontiguousarray(out)


данные = np.load(os.path.join(ЗДЕСЬ, 'out', 'stroke_tail_dump.npz'))

отлич = 0
итого = 0
макс_расх = 0.0
макс_бит = 0
бит_всего = 0
эл_всего = 0
т0 = time.time()
np.convolve = перехват_seq
try:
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
        эт = данные['в.out_%d' % i]
        тот_же = bool(int(данные['в.тот_же_%d' % i]))

        class С:
            nm, nr = int(m[0]), int(m[1])

        class К:
            форма = 'плоская' if m[2] else 'круглая'
            остриё = float(m[3])

        D2 = до.copy()
        ответ = родная(D2, С(), К(), p, расп, Вых, Hг, неровн, i0, i1, f0, f1,
                       float(m[5]), float(m[6]), float(m[7]), bool(m[8]))
        D2 = np.ascontiguousarray(np.asarray(ответ, np.float64))
        итого += 1
        if not тот_же:                       # считающие вызовы
            if not np.array_equal(D2.view(np.uint64), эт.view(np.uint64)):
                отлич += 1
                дельта = np.abs(D2 - эт)
                р = float(np.nanmax(дельта))
                б = int((D2.view(np.uint64) != эт.view(np.uint64)).sum())
                макс_расх = max(макс_расх, р)
                макс_бит = max(макс_бит, б)
                бит_всего += б
                эл_всего += эт.size
        if итого % 50 == 0:
            w('прогресс %d · %.0f c' % (итого, time.time() - т0))
finally:
    np.convolve = настоящий

w('вызовов: %d · с seq-порядком D отличается: %d · макс |ΔD| = %.3e · макс несовп.бит = %d · '
  'всего несовп.бит %d из %d · макс бит/элем = %.4f'
  % (итого, отлич, макс_расх, макс_бит, бит_всего, эл_всего,
     бит_всего / max(эл_всего, 1)))
w('время %.0f c' % (time.time() - т0))
print('вызовов: %d · отличается: %d · макс |ΔD| = %.3e · макс бит = %d · долей бит = %.5f'
      % (итого, отлич, макс_расх, макс_бит, бит_всего / max(эл_всего, 1)))
лог.close()
