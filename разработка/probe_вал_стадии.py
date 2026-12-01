# -*- coding: utf-8 -*-
"""Где именно ядро `_валик_бока` расходится с numpy: сверка промежуточных стадий.

    python probe_вал_стадии.py            # сама подбирает расходящийся случай
    python probe_вал_стадии.py W ds nm nr nc n seed густо

Генератор тот же, что в `verify_stroke_tail.py` (синтетика). Сверяем по битам:
полна, жмёт, ряд, кромка, ядро (hanning), доля, лёг, кр, вес.
"""
import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)
sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))
DLL = os.environ.get('KISTBOX_DLL', os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б = ctypes.CDLL(DLL)
б.dbg_tail_valik_f64.argtypes = [ctypes.c_void_p] * 14 + [ctypes.c_double] * 3 + \
    [ctypes.c_void_p] * 2 + [ctypes.c_void_p] * 9
б.dbg_tail_valik_f64.restype = ctypes.c_int

from кисть import укладка                                        # noqa: E402
В = укладка.Ч._ВАЛИК
зажать = укладка.зажать


def у(a):
    return ctypes.c_void_p(a.ctypes.data)


def сгенерировать(W, ds, nm, nr, nc, n, seed, густо):
    r = np.random.default_rng(seed)
    D = np.where(r.random((n, nm)) < 0.75, np.abs(r.standard_normal((n, nm))) * 0.1, 0.0)
    D[0, 0] = np.nan
    p = np.clip(r.standard_normal(n) * 0.35 + 0.65, 0.0, 1.3)
    расп = 0.9 + 0.2 * r.random(n)
    Вых = np.abs(r.standard_normal((nc, nr))) * 0.02
    Hг = np.abs(r.standard_normal(nr)) * 0.01 + np.where(r.random(nr) < 0.2, 0.0, 1e-3)
    неровн = np.abs(r.standard_normal((nc, nr))) * 0.5
    i0 = np.sort(r.integers(0, nc, n)).astype(np.int64)
    i1 = np.minimum(i0 + 1, nc - 1)
    f1 = (r.random(n) * 0.999)[:, None]
    f0 = 1.0 - f1
    return D, p, расп, Вых, Hг, неровн, i0, i1, f0, f1


def этапы(D, p, расп, Вых, Hг, неровн, i0, i1, f0, f1, ds, W, густо):
    n, nm = D.shape
    nc, nr = Вых.shape
    полна = зажать(((Вых / Hг[None, :]).mean(axis=1) - В[8]) / В[9], 0.0, 1.0)
    жмёт = зажать((p - В[1]) / В[2], 0.0, 1.2) * (полна[i0] * f0[:, 0] + полна[i1] * f1[:, 0])
    ряд = D.sum(axis=1)
    жив = (ряд > 0) & (жмёт > 0)
    порог, m = (0.25 * ряд / np.maximum(np.count_nonzero(D, axis=1), 1))[:, None], nm // 2
    кромка = (np.argmax(D[:, :m] > порог, axis=1),
              nm - 1 - np.argmax(D[:, :nm - m - 1:-1] > порог, axis=1))
    шаг = (W / nm) * расп
    nk = max(int(round(В[3] * W / ds)), 1)
    ядро = np.hanning(nk + 2)[1:-1]
    ядро = ядро / ядро.sum()
    место, круто, ширь = max(В[5] * W, 1.0), max(В[6] * W, 0.6), max(В[7] * W, 1.0)
    ж = np.nonzero(жив)[0]
    k = np.arange(-1, min(int(np.ceil((место + 3.0 * ширь) / (0.5 * W / nm))) + 2, nm))
    сила = густо * (1.0 - укладка._острая(W, 1.0)) * В[0] * float(зажать((100.0 / W) ** 0.5, 1.0, 1.12))
    доля = np.zeros(n)
    лёг_о, кр_о, вес_о = [], [], []
    for бок, гр in ((0, 0), (1, nr - 1)):
        запас = неровн[:, гр] / max(float(неровн[:, гр].mean()), 1e-6)
        запас = зажать(запас[i0] * f0[:, 0] + запас[i1] * f1[:, 0], 0.0, 2.0) ** В[4]
        часть = 0.5 * сила * жмёт * запас * жив
        доля += часть
        if len(ж) == 0:
            лёг_о.append(np.zeros(0)); кр_о.append((np.zeros(0), np.zeros(0)))
            вес_о.append(np.zeros((0, len(k)))); continue
        лёг = np.convolve(часть * ряд, ядро)
        лёг, за = лёг[:n][ж], float(лёг[n:].sum())
        лёг = лёг.copy()
        лёг[-min(len(ж), nk):] += за / min(len(ж), nk)
        е = кромка[бок]
        кр = (np.convolve(е * жив, ядро, 'same') / np.maximum(np.convolve(жив * 1.0, ядро, 'same'),
                                                              1e-9))[ж]
        jj = (np.floor(кр).astype(np.intp)[:, None] + k) if бок == 0 else \
             (np.ceil(кр).astype(np.intp)[:, None] - k)
        d = ((jj - кр[:, None]) if бок == 0 else (кр[:, None] - jj)) * шаг[ж, None] - место
        годные = (jj >= 0) & (jj < nm)
        jj = np.where(годные, jj, 0)
        край = (d > -место - 0.5 * шаг[ж, None]) * (D[ж[:, None], jj] > 0)
        вес = np.where(d < 0, np.exp(-(d / круто) ** 2), np.exp(-(d / ширь) ** 2)) * край * годные
        доля_б = лёг / np.maximum(вес.sum(axis=1), 1e-9)
        лёг_о.append(лёг)
        кр_о.append((кр, доля_б))
        вес_о.append(вес)
    return dict(полна=полна, жмёт=жмёт, ряд=ряд, кромка=кромка, ядро=ядро, nk=nk, ж=ж,
                доля=доля, лёг=лёг_о, кр=кр_о, вес=вес_о, сила=сила, k=len(k))


def сравнить(имя, эт, наш):
    эт = np.asarray(эт, np.float64)
    наш = np.asarray(наш, np.float64)
    if эт.shape != наш.shape or not np.array_equal(эт.view(np.uint64), наш.view(np.uint64)):
        d = np.nonzero(эт.ravel().view(np.uint64) != наш.ravel().view(np.uint64))[0]
        print('!! %s: расходится %d из %d, первый idx %s (эт=%r наш=%r)'
              % (имя, len(d), эт.size, d[:3] if len(d) else '-',
                 эт.ravel()[d[:1]] if len(d) else None, наш.ravel()[d[:1]] if len(d) else None))
        return False
    print('   %s — то же' % имя)
    return True


def прогн(W, ds, nm, nr, nc, n, seed, густо):
    D, p, расп, Вых, Hг, неровн, i0, i1, f0, f1 = сгенерировать(W, ds, nm, nr, nc, n, seed, густо)
    э = этапы(D, p, расп, Вых, Hг, неровн, i0, i1, f0, f1, ds, W, густо)
    nk = э['nk']
    if nk > 15:
        return None
    buf = lambda s: np.zeros(s, np.float64)
    bж, bп, bр = buf(n), buf(nc), buf(n)
    bкр, bя = buf(2 * n), buf(max(nk, 1))
    nkv = np.zeros(1, np.int64)
    bд, bл, bк = buf(n), buf(2 * n), buf(2 * n)
    bв = buf(2 * n * 128 + 512)          # + зона отладочного слепка full1/sig1 из ядра
    в = np.ascontiguousarray(np.array(list(В) + list(укладка.Ч._ОСТРАЯ[:2]), np.float64))
    б.dbg_tail_valik_f64(у(D), n, nm, у(p), у(расп), у(Вых), у(неровн), у(Hг), nc, nr,
                         у(i0), у(i1), у(f0), у(f1), ds, W, э['сила'], у(в), у(в[11:]),
                         у(bж), у(bп), у(bр), у(bкр), у(bя), у(nkv),
                         у(bд), у(bл), у(bк), у(bв))
    ok = True
    ok &= сравнить('nk', np.array([nk], np.float64), nkv.astype(np.float64))
    ok &= сравнить('полна', э['полна'], bп)
    ok &= сравнить('жмёт', э['жмёт'], bж)
    ok &= сравнить('ряд', э['ряд'], bр)
    ok &= сравнить('кромка0', э['кромка'][0], bкр[0::2])
    ok &= сравнить('кромка1', э['кромка'][1], bкр[1::2])
    ok &= сравнить('ядро', э['ядро'], bя[:nk])
    ok &= сравнить('доля', э['доля'], bд)
    ж = э['ж']
    if len(ж) == 0:
        return ok
    for бок in (0, 1):
        ok &= сравнить('лёг[%d]' % бок, э['лёг'][бок], bл[бок * n:бок * n + len(ж)])
        ok &= сравнить('кр[%d]' % бок, э['кр'][бок][0], bк[бок * n:бок * n + len(ж)])
        kk = э['k']
        этв = э['вес'][бок]
        нашв = bв[бок * n * 128:бок * n * 128 + len(ж) * 128].reshape(len(ж), 128)[:, :kk]
        ok &= сравнить('вес[%d]' % бок, этв, нашв)
    return ok


def main():
    if len(sys.argv) > 1:
        a = sys.argv[1:]
        прогн(float(a[0]), float(a[1]), int(a[2]), int(a[3]), int(a[4]), int(a[5]),
              int(a[6]), float(a[7]))
        return
    rng = np.random.default_rng(1234)
    for проба in range(600):
        W, ds = rng.choice([40.0, 22.0, 8.0, 5.0, 56.0, 14.0]), 1.0
        nm = int(rng.choice([16, 32, 60]))
        nr = int(rng.choice([2, 3, 4]))
        nc, n = int(rng.choice([3, 30, 90])), int(rng.choice([4, 17, 70]))
        seed = int(rng.integers(1 << 30))
        густо = float(rng.choice([0.0, 1.0, 0.55]))
        r = np.random.default_rng(seed)
        D = np.where(r.random((n, nm)) < 0.75, np.abs(r.standard_normal((n, nm))) * 0.1, 0.0)
        D[0, 0] = np.nan
        p = np.clip(r.standard_normal(n) * 0.35 + 0.65, 0.0, 1.3)
        # прогоняем тот же случай целиком (тот же seed → те же массивы)
        эт = этапы(D, *сгенерировать(W, ds, nm, nr, nc, n, seed, густо)[1:],
                   1.0, float(W), густо)
        if эт['nk'] > 15:
            continue
        if len(эт['ж']) == 0:
            continue
        ok = прогн(float(W), 1.0, nm, nr, nc, n, seed, густо)
        print('#%d ok=%s' % (проба, ok), flush=True)
        if ok is False:
            print('первый расходящийся случай #%d: W=%s nm=%d nr=%d nc=%d n=%d seed=%d густо=%s'
                  % (проба, W, nm, nr, nc, n, seed, густо))
            return
    print('расхождений нет')


if __name__ == '__main__':
    main()
