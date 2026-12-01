# -*- coding: utf-8 -*-
"""Побитовая сверка `tail_valik_f64` с движком на НАСТОЯЩИХ вызовах (`dump_stroke_tail.py`).

    python verify_stroke_tail.py

Каждый снятый вызов `_валик_бока` считается дважды: оригиналом (проверка, что снимок
воспроизводится — эталон тот же побитово) и ядром. Сравнение — `np.array_equal(a.view(
np.uint64), b.view(np.uint64))` по `D` после. Ядро на отказе (редкая ветка `_замкнуть`)
не имеет права тронуть `D`; такие вызовы считаются отдельно. Окна свёртки любой длины
(> 15 — CBLAS `ddot`-ветка, `BLAS_порядок.md` §2) теперь считает ядро (`dot_blas`).
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)
sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))

б = ctypes.CDLL(os.environ.get('KISTBOX_DLL',
                               os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll')))
б.tail_valik_f64.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
                             ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                             ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
                             ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                             ctypes.c_double, ctypes.c_double, ctypes.c_double,
                             ctypes.c_uint8, ctypes.c_uint8, ctypes.c_double,
                             ctypes.c_void_p, ctypes.c_void_p]
б.tail_valik_f64.restype = ctypes.c_int
б.tail_zona_f64.argtypes = [ctypes.c_void_p] * 5 + [ctypes.c_size_t] * 2 + \
    [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
     ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
б.tail_zona_f64.restype = ctypes.c_int
б.tail_osel_f64.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_void_p,
                            ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
                            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                            ctypes.c_double, ctypes.c_uint8, ctypes.c_void_p,
                            ctypes.c_void_p, ctypes.c_void_p]
б.tail_osel_f64.restype = ctypes.c_int

from кисть import укладка                                        # noqa: E402

родная = укладка._валик_бока        # не подменённая: `native` сюда не подключался


class С:
    def __init__(self, nm, nr):
        self.nm, self.nr = nm, nr


class К:
    def __init__(self, плоская, остриё):
        self.форма = 'плоская' if плоская else 'круглая'
        self.остриё = остриё


def у(a):
    return ctypes.c_void_p(a.ctypes.data)


def равно(a, b):
    return a.shape == b.shape and np.array_equal(a.view(np.uint64), b.view(np.uint64))


СНИМОК = os.path.join(ЗДЕСЬ, 'out', 'stroke_tail_dump.npz')
if not os.path.exists(СНИМОК):     # снимок в git-игноре: на чистой копии гейт пропускаем, а не роняем
    print('нет %s — сначала `python dump_stroke_tail.py`' % os.path.relpath(СНИМОК, ЗДЕСЬ))
    sys.exit(0)
данные = np.load(СНИМОК)
вал = np.ascontiguousarray(np.array(list(укладка.Ч._ВАЛИК) + list(укладка.Ч._ОСТРАЯ[:2]),
                                    np.float64))

вызовов = отказов = плохо = снимок_встал = 0
макс_расход = 0.0
плохо_лист = []
i = 0
while 'в.D_%d' % i in данные:
    до = np.ascontiguousarray(данные['в.D_%d' % i], np.float64)
    эт_снят = данные['в.out_%d' % i]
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
    тот_же = bool(int(данные['в.тот_же_%d' % i]))
    nm, nr = int(m[0]), int(m[1])
    ds, W, густо, нет = float(m[5]), float(m[6]), float(m[7]), bool(m[8])
    n, nc = int(m[10]), int(m[11])
    с, к = С(nm, nr), К(bool(m[2]), float(m[3]))

    эт = родная(до.copy(), с, к, p, расп, Вых, Hг, неровн, i0, i1, f0, f1, ds, W, густо, нет)
    if not равно(эт, эт_снят):
        плохо += 1
        плохо_лист.append('#%d: снимок не воспроизводится оригиналом (%d/%d бит)'
                          % (i, int((эт.view(np.uint64) != эт_снят.view(np.uint64)).sum()), эт.size))
        i += 1
        continue
    снимок_встал += 1

    D2 = до.copy()
    код = б.tail_valik_f64(у(D2), n, nm, у(p), у(расп), у(Вых), у(неровн), у(Hг), nc, nr,
                           у(i0), у(i1), у(f0), у(f1),
                           ds, W, густо, 1 if нет else 0, 1 if bool(m[2]) else 0, float(m[3]),
                           у(вал), у(вал[11:]))
    if код:
        отказов += 1
        if not равно(D2, до):
            плохо += 1
            плохо_лист.append('#%d: ядро отвергло, но тронуло D' % i)
    else:
        вызовов += 1
        if not равно(D2, эт):
            плохо += 1
            расход = float(np.abs(D2 - эт).max())
            макс_расход = max(макс_расход, расход)
            плохо_лист.append('#%d: D не совпал, макс %.3e (%d/%d бит)%s'
                              % (i, расход,
                                 int((D2.view(np.uint64) != эт.view(np.uint64)).sum()), эт.size,
                                 ' — тот же был' if тот_же else ''))
    i += 1

for с_ in плохо_лист[:8]:
    print('!!', с_)
print('\n_валик_бока — сверка ядра с оригиналом:')
print('   снято %d · воспроизведено оригиналом %d · ядро применило %d · отказ (редкие ветки) %d'
      % (i, снимок_встал, вызовов, отказов))

# ── синтетика: собирающая ветка на окнах любой длины — в т. ч. ≥ 16 (BLAS-ветка `ddot`,
# `dot_blas` в ядре). ds мельчает → nk = round(_ВАЛИК[3]·W/ds) растёт до ~60 (на листе 27..71).
син_всего = син_изменено = син_плохо = 0
nk_виды = set()
rng = np.random.default_rng(1234)
for проба in range(600):
    W = rng.choice([40.0, 22.0, 8.0, 5.0, 56.0, 14.0])
    ds = float(rng.choice([1.0, 1.0, 0.5, 0.5, 0.25]))
    nk_виды.add(max(int(round(укладка.Ч._ВАЛИК[3] * W / ds)), 1))
    nm = int(rng.choice([16, 32, 60]))
    nr = int(rng.choice([2, 3, 4]))
    nc, n = int(rng.choice([3, 30, 90])), int(rng.choice([4, 17, 70]))
    seed = int(rng.integers(1 << 30))
    r = np.random.default_rng(seed)
    D = np.where(r.random((n, nm)) < 0.75, np.abs(r.standard_normal((n, nm))) * 0.1, 0.0)
    D[0, 0] = np.nan                                   # NaN сквозь суммы/clip тоже сверяем
    p = np.clip(r.standard_normal(n) * 0.35 + 0.65, 0.0, 1.3)
    расп = 0.9 + 0.2 * r.random(n)
    Вых = np.abs(r.standard_normal((nc, nr))) * 0.02
    Hг = np.abs(r.standard_normal(nr)) * 0.01 + np.where(r.random(nr) < 0.2, 0.0, 1e-3)
    неровн = np.abs(r.standard_normal((nc, nr))) * 0.5
    i0 = np.sort(r.integers(0, nc, n)).astype(np.int64)
    i1 = np.minimum(i0 + 1, nc - 1)
    f1 = (r.random(n) * 0.999)[:, None]
    f0 = 1.0 - f1
    густо = float(rng.choice([0.0, 1.0, 0.55]))
    нет = bool(rng.random() < 0.15)
    форма = str(rng.choice(['плоская', 'круглая']))
    остриё = float(rng.choice([0.0, 1.0, 0.5]))
    с, к = С(nm, nr), К(форма == 'плоская', остриё)
    эт = родная(D.copy(), с, к, p, расп, Вых, Hг, неровн, i0, i1, f0, f1, ds, W, густо, нет)
    D2 = D.copy()
    код = б.tail_valik_f64(у(D2), n, nm, у(p), у(расп), у(Вых), у(неровн), у(Hг), nc, nr,
                           у(i0), у(i1), у(f0), у(f1), ds, W, густо,
                           1 if нет else 0, 1 if форма == 'плоская' else 0, остриё,
                           у(вал), у(вал[11:]))
    син_всего += 1
    if код:
        if not np.array_equal(D2.view(np.uint64), D.view(np.uint64)):
            син_плохо += 1
            плохо_лист.append('синт #%d: отказ, но тронуло D (W=%s nm=%d nr=%d n=%d)'
                              % (проба, W, nm, nr, n))
        continue
    if not np.array_equal(D2.view(np.uint64), эт.view(np.uint64)):
        син_плохо += 1
        if len(плохо_лист) < 24:
            плохо_лист.append('синт #%d: D не совпал (%d/%d бит, макс %.3e) W=%s nk=%d nm=%d '
                              'nr=%d nc=%d n=%d густо=%s нет=%s форма=%s seed=%d'
                              % (проба, int((D2.view(np.uint64) != эт.view(np.uint64)).sum()),
                                 эт.size, float(np.nanmax(np.abs(D2 - эт))),
                                 W, max(int(round(укладка.Ч._ВАЛИК[3] * W / ds)), 1),
                                 nm, nr, nc, n, густо, нет, форма, seed))
    if not np.array_equal(D2.view(np.uint64), D.view(np.uint64)):
        син_изменено += 1

for с_ in плохо_лист[8:]:
    print('!!', с_)
print('   синтетика: %d проб (изменяющих D %d) · несовпало %d · окна nk: %s'
      % (син_всего, син_изменено, син_плохо, sorted(nk_виды)))

# ═══════════════════════ `_зона_кома` (`укладка:1760`) ═══════════════════════
родная_зона = укладка._зона_кома
родная_осел = укладка._осел
ком15 = np.ascontiguousarray(np.array(укладка.Ч._КОМ, np.float64))


def зона_ядром(ком, D, Xл, Yл, u, bh, bw, W, V):
    n, nm = D.shape
    z = np.zeros(bh * bw, np.uint8)
    p = np.zeros(bh * bw, np.int64)
    q = np.zeros(bh * bw, np.float64)
    mt = np.zeros(4, np.int64)
    код = б.tail_zona_f64(у(ком), у(D), у(Xл), у(Yл), у(u), n, nm, у(V), bh, bw, float(W),
                          у(ком15), у(z), у(p), у(q), у(mt))
    if код:
        return None
    h, w = int(mt[2]), int(mt[3])
    return (int(mt[0]), int(mt[1]), z[:h * w].reshape(h, w).view(np.bool_),
            p[:h * w].reshape(h, w), q[:h * w].reshape(h, w))


def зона_равна(a, b):
    if a is None or b is None:
        return a is None and b is None
    if a[0] != b[0] or a[1] != b[1] or a[2].shape != b[2].shape:
        return False
    return (np.array_equal(a[2].view(np.uint8), b[2].view(np.uint8))
            and np.array_equal(a[3], b[3])
            and np.array_equal(a[4].view(np.uint64), b[4].view(np.uint64)))


def осел_ядром(V, ц, W, зона, одна):
    """Ядро `_осел`: (V', ц') или (V, ц) как оригинал на no-op. Буферы — новые массивы."""
    hv, hw = V.shape
    ц_акт = ц is not None and not одна
    v2 = np.zeros_like(V)
    ц2 = np.zeros(ц.shape, np.float64) if ц_акт else None
    if зона is None:
        зу = зx = h = w = 0
        аргз = (None, None, None)
    else:
        зу, зx = зона[0], зона[1]
        h, w = зона[2].shape
        аргз = (у(зона[2]), у(зона[3]), у(зона[4]))
    код = б.tail_osel_f64(у(V), hv, hw, None if ц is None else у(ц),
                          зу, зx, h, w, *аргз,
                          float(W), 1 if одна else 0, у(ком15), у(v2),
                          None if ц2 is None else у(ц2))
    if код:
        return V, ц
    return v2, (ц2 if ц_акт else ц)


з_прим = з_отк = з_плохо = 0
i = 0
while 'з.ком_%d' % i in данные:
    ком = np.ascontiguousarray(данные['з.ком_%d' % i], np.float64)
    D = np.ascontiguousarray(данные['з.D_%d' % i], np.float64)
    Xл = np.ascontiguousarray(данные['з.Xл_%d' % i], np.float64)
    Yл = np.ascontiguousarray(данные['з.Yл_%d' % i], np.float64)
    u = np.ascontiguousarray(данные['з.u_%d' % i], np.float64)
    V = np.ascontiguousarray(данные['з.V_%d' % i], np.float64)
    m = данные['з.meta_%d' % i]
    bh, bw, W = int(m[0]), int(m[1]), float(m[2])
    эт = родная_зона(ком, D, Xл, Yл, u, bh, bw, W, V)
    наш = зона_ядром(ком, D, Xл, Yл, u, bh, bw, W, V)
    if not зона_равна(наш, эт):
        з_плохо += 1
        if len(плохо_лист) < 24:
            плохо_лист.append('зона #%d: расхождение с оригиналом (ядро %s, оригинал %s)'
                              % (i, 'None' if наш is None else 'ок',
                                 'None' if эт is None else 'ок'))
    if эт is None:
        з_отк += 1
    else:
        з_прим += 1
        # и сверка со снятым ответом движка (эталон живого прогона)
        снят_з = (int(данные['з.о.y0_%d' % i]), int(данные['з.о.x0_%d' % i]),
                  данные['з.о.маска_%d' % i].view(np.bool_),
                  данные['з.о.прядь_%d' % i], данные['з.о.путь_%d' % i])
        if not зона_равна(наш, снят_з):
            з_плохо += 1
            if len(плохо_лист) < 24:
                плохо_лист.append('зона #%d: ядро не совпала со снятым ответом' % i)
    i += 1
print('\n_зона_кома — сверка ядра с оригиналом:')
print('   снято %d · зона есть у %d · ответ None у %d · несовпало %d'
      % (i, з_прим, з_отк, з_плохо))

# ═══════════════════════ `_осел` (`укладка:1847`) ═══════════════════════
с_прим = с_отк = с_плохо = 0
i = 0
while 'с.V_%d' % i in данные:
    V = np.ascontiguousarray(данные['с.V_%d' % i], np.float64)
    ц = (np.ascontiguousarray(данные['с.ц_%d' % i], np.float64)
         if 'с.ц_%d' % i in данные else None)
    m = данные['с.зона_мету_%d' % i]
    есть_з, одна, W = bool(m[0]), bool(m[1]), float(m[2])
    if есть_з:
        зона = (int(m[3]), int(m[4]),
                данные['с.маска_%d' % i].view(np.bool_),
                np.ascontiguousarray(данные['с.прядь_%d' % i], np.int64),
                np.ascontiguousarray(данные['с.путь_%d' % i], np.float64))
    else:
        зона = None
    этV, этц = родная_осел(V, ц, W, зона, одна)
    v2, ц2 = осел_ядром(V, ц, W, зона, одна)
    тронут = этV is not V
    if тронут:
        с_прим += 1
        if not np.array_equal(v2.view(np.uint64), этV.view(np.uint64)):
            с_плохо += 1
            if len(плохо_лист) < 24:
                плохо_лист.append('осел #%d: V не совпал (%d/%d бит)'
                                  % (i, int((v2.view(np.uint64) != этV.view(np.uint64)).sum()),
                                     этV.size))
        if этц is not ц and not np.array_equal(ц2.view(np.uint64), этц.view(np.uint64)):
            с_плохо += 1
            if len(плохо_лист) < 24:
                плохо_лист.append('осел #%d: цвет не совпал' % i)
    else:
        с_отк += 1
        if not np.array_equal(v2.view(np.uint64), V.view(np.uint64)):
            с_плохо += 1
            if len(плохо_лист) < 24:
                плохо_лист.append('осел #%d: оригинал не тронул, а ядро переписало' % i)
    # и сверка с эталоном живого прогона из снимка
    if not np.array_equal(данные['с.о.V_%d' % i].view(np.uint64), этV.view(np.uint64)):
        с_плохо += 1
        if len(плохо_лист) < 24:
            плохо_лист.append('осел #%d: оригинал не воспроизвёл снимок' % i)
    i += 1
print('_осел — сверка ядра с оригиналом:')
print('   снято %d · переписало %d · без изменений %d · несовпало %d'
      % (i, с_прим, с_отк, с_плохо))

# ── синтетика зоны+осела с ЦВЕТОМ (на листе все ходы были в одну краску, `одна=1`;
#    цветная ветка `_осел` снимком не покрыта — покрываем сборными сценами)
syn_з = syn_зо = syn_цв = 0
for проба in range(200):
    r = np.random.default_rng(9000 + проба)
    W = float(r.uniform(25.0, 150.0))
    nm = int(r.choice([40, 60, 100]))
    n = int(r.choice([40, 150, 400]))
    u = np.linspace(0.0, W, nm)
    г = r.uniform(0.4, 1.0)                      # шаг пути
    крив = r.uniform(-0.004, 0.004)
    xs = np.arange(n)[:, None] * г * np.cos(np.arange(n)[:, None] * крив) + 2.0 * W
    ys = np.arange(n)[:, None] * г * np.sin(np.arange(n)[:, None] * крив) * 0.4 + 3.0 * W
    Xл = xs + 0.3 * W * (r.random((1, nm)) - 0.5)
    Yл = ys + 0.3 * W * (r.random((1, nm)) - 0.5)
    D = np.where(r.random((n, nm)) < 0.7, np.abs(r.standard_normal((n, nm))) * 0.02, 0.0)
    D[n // 2:, :] *= 1.0
    ком = np.where(r.random((n, nm)) < 0.05, np.abs(r.standard_normal((n, nm))) * 0.02, 0.0)
    bh = int(ys.max() + W) + 8
    bw = int(xs.max() + W) + 8
    V = np.abs(r.standard_normal((bh, bw))) * 0.002
    yy, xx = int(ys[-1, 0]), int(xs[-1, 0])
    V[max(yy - 2, 0):yy + 3, max(xx - 2, 0):xx + 3] = r.uniform(0.2, 1.2)   # ком у конца
    for (цветна, одна) in ((False, False), (True, True)):
        ц = np.abs(r.standard_normal((bh, bw, 3))) * 0.5 if not одна else None
        этз = родная_зона(ком, D, Xл, Yл, u, bh, bw, W, V)
        нашз = зона_ядром(ком, D, Xл, Yл, u, bh, bw, W, V)
        syn_з += 1
        if not зона_равна(нашз, этз):
            syn_цв += 1
            if len(плохо_лист) < 24:
                плохо_лист.append('синт зона #%d(%s): расхождение' % (проба, 'цв' if not одна else '1к'))
        if этз is None:
            continue
        syn_зо += 1
        этV, этц = родная_осел(V, ц, W, этз, одна)
        v2, ц2 = осел_ядром(V, ц, W, этз, одна)
        if not np.array_equal(v2.view(np.uint64), этV.view(np.uint64)):
            syn_цв += 1
            if len(плохо_лист) < 24:
                плохо_лист.append('синт осел-V #%d(%s): расхождение'
                                  % (проба, '1к' if одна else 'цв'))
        elif этц is not ц and not np.array_equal(ц2.view(np.uint64), этц.view(np.uint64)):
            syn_цв += 1
            if len(плохо_лист) < 24:
                плохо_лист.append('синт осел-цвет #%d: расхождение' % проба)

print('   синтетика зона+осел: %d зон · %d с оседанием (цветных вкл.) · несовпало %d'
      % (syn_з, syn_зо, syn_цв))

# ═══════════════════════ `_сомкнуть` (`укладка:583`) ═══════════════════════
б.tail_somknut_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                               ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
                               ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_int64]
б.tail_somknut_f64.restype = None
родная_сомкнуть = укладка._сомкнуть
V0с, шагов, dt, степень, потолок = (float(x) for x in данные['СМЫК'])


def сомкнуть_ядром(V_р, низ, сух, текуче, разбавитель, мм):
    """Обвязка `native._сомкнуть` теми же строками: рамка/склон — numpy, цикл — ядро."""
    преж = укладка.Ч._ММ
    укладка.Ч._ММ = мм
    try:
        n = int(min(np.ceil(шагов * float(текуче) * мм ** 2), потолок))
        есть = V_р > 0.0
        рамка = укладка._рамка(есть & (сух > 0.0), 2)
        if n <= 0 or рамка is None:
            return V_р, False
        склон = укладка._склон_кромки(есть, разбавитель)
        V = np.array(V_р[рамка])                                 # копия: ядро пишет в неё
        b = np.ascontiguousarray(низ[рамка])
        м = np.ascontiguousarray(есть[рамка].view(np.uint8))
        е = None if склон is None else np.ascontiguousarray(np.maximum(склон[рамка], 0.05))
        hh, ww = V.shape
        б.tail_somknut_f64(у(V), у(b), у(м), None if е is None else у(е), hh, ww,
                           V0с, dt, степень, n)
        итог = V_р.copy()
        итог[рамка] = (V_р[рамка] + (np.maximum(V, 0.0) - V_р[рамка])
                       * укладка.зажать(сух[рамка], 0.0, 1.0))
        return итог * (V_р.sum() / max(float(итог.sum()), 1e-12)), е is not None
    finally:
        укладка.Ч._ММ = преж


сом_прим = сом_нет = сом_плохо = сом_склон = 0
i = 0
while 'ф.V_р_%d' % i in данные:
    V_р = np.ascontiguousarray(данные['ф.V_р_%d' % i], np.float64)
    низ = np.ascontiguousarray(данные['ф.низ_%d' % i], np.float64)
    сух = np.ascontiguousarray(данные['ф.сух_%d' % i], np.float64)
    м = данные['ф.meta_%d' % i]
    текуче, разбавитель, мм = float(м[0]), float(м[1]), float(м[2])
    преж = укладка.Ч._ММ
    укладка.Ч._ММ = мм
    эт = родная_сомкнуть(V_р, низ, сух, текуче, разбавитель)
    укладка.Ч._ММ = преж
    наш, е_был = сомкнуть_ядром(V_р, низ, сух, текуче, разбавитель, мм)
    сом_склон += int(е_был)
    if наш is V_р and эт is V_р:
        сом_нет += 1                                     # без шагов/рамки — тот же массив
    elif (наш.shape == эт.shape
          and np.array_equal(наш.view(np.uint64), эт.view(np.uint64))):
        сом_прим += 1
    else:
        сом_плохо += 1
        if len(плохо_лист) < 24:
            плохо_лист.append('сомкнуть #%d: ядро не совпало с оригиналом' % i)
    снят = данные['ф.out_%d' % i]
    if эт.shape != снят.shape or not np.array_equal(
            np.asarray(эт).view(np.uint64), снят.view(np.uint64)):
        сом_плохо += 1
        if len(плохо_лист) < 24:
            nd = int((np.asarray(эт).ravel().view(np.uint64)
                      != снят.ravel().view(np.uint64)).sum())
            плохо_лист.append('сомкнуть #%d: оригинал не воспроизвёл снимок (%d/%d пикс., '
                              'макс %.3e, тек=%r разб=%r мм=%r)'
                              % (i, nd, эт.size,
                                 float(np.abs(np.asarray(эт) - снят).max()),
                                 текуче, разбавитель, мм))
    i += 1
print('_сомкнуть — сверка ядра с оригиналом:')
print('   снято %d · растеклось %d · без изменений %d · со склоном края %d · несовпало %d'
      % (i, сом_прим, сом_нет, сом_склон, сом_плохо))

# синтетика: обе ветки склона (со `склон` и без), разная текучесть/маски
syn_с = syn_с_плохо = 0
for проба in range(60):
    r = np.random.default_rng(77000 + проба)
    h, w = int(r.integers(20, 80)), int(r.integers(20, 80))
    cy, cx = h // 2, w // 2
    rr_ = int(r.integers(3, min(h, w) // 2 - 1))
    yy, xx = np.mgrid[0:h, 0:w]
    пятно = (yy - cy) ** 2 + (xx - cx) ** 2 <= rr_ * rr_
    V_р = np.where(пятно, np.abs(r.standard_normal((h, w))) * 0.4 + 0.05, 0.0)
    низ = np.where(пятно, r.standard_normal((h, w)) * 0.1, 0.0)
    сух = np.where(пятно, np.clip(r.standard_normal((h, w)) * 0.5 + 0.5, 0.0, 1.0), 0.0)
    текуче = float(r.uniform(0.05, 1.0))
    разбавитель = float(r.uniform(0.0, 1.0)) if проба % 2 else 0.0
    эт = родная_сомкнуть(V_р, низ, сух, текуче, разбавитель)
    наш, е_был = сомкнуть_ядром(V_р, низ, сух, текуче, разбавитель, 1.0)
    syn_с += 1
    if (наш is not эт) and (наш.shape != эт.shape or not np.array_equal(
            наш.view(np.uint64), эт.view(np.uint64))):
        syn_с_плохо += 1
        if len(плохо_лист) < 24:
            плохо_лист.append('синт сомкнуть #%d: расхождение' % проба)
print('   синтетика сомкнуть: %d сцен (обе ветки склона) · несовпало %d' % (syn_с, syn_с_плохо))
for с_ in плохо_лист[8:]:
    print('!!', с_)
итог = плохо + син_плохо + з_плохо + с_плохо + syn_цв + сом_плохо + syn_с_плохо
print('\n   итого несовпало %d %s' % (итог, '✓' if итог == 0 else '✗'))
sys.exit(1 if итог else 0)
