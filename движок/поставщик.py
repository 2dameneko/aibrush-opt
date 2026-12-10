# -*- coding: utf-8 -*-
"""R1: векторный поставщик мазков — план мазков этапа пачкой (SoA-описания R2 §2.1).

Включение: `paint_copy2.py --поставщик вектор` (дефолт `лист` — прежний путь, побитовый
эталон). Поставщик живёт в main: рождение мазков и было в main — П8/P9: оно и есть
узкое место пульного режима (host-цикл 70–79 % wall на тонких стилях).

Этапы 2–4 рождают мазки чанками (ЧАНК точек сетки), три фазы на чанк:
  A — геометрия без rng (вектор): сетка обхода (тот же порядок, что `обход`), RK2
      интегрирование поля ПОПЕРЁК мазков для обоих знаков (геометрия streamline не
      зависит от rng: джиттер пишется только в записываемые точки, выход за холст
      проверяется по недожиттеренным координатам), выбор кисти/длины/нажима по полю;
  B — сборка (вектор): rng-смета по чанку (число жребиев на точку известно из
      геометрии — PCG64-поток не зависит от формы тяги, `rng.random(n)` == n
      последовательных `random()`, стенд R1; неиспользованный остаток блока
      сматывается `bit_generator.advance`, сверен со стенда), пути с джиттером,
      тон (тон_скаляр == tone_jitter, проверено П6), пакетный путь.жест
      (_осевая/_эрмит/«остановка»);
  C — поштучно: Ход и поля журнала функциями движка (путь._поля_хода/_с_ходом),
      path_rng из advance-состояний, пул кистей, h.мазок — тот же порядок, те же
      жребии, побитово тот же журнал.

Переупаковка «строка → массив» примитивов побитово стабильна (стенд
`out\\_r1_rust_supplier\\stop1_primitives.py`): sin/cos/hypot/pow/clip/sqrt;
prefix-sum — pad-accumulate 2D == построчный 1D; pairwise-sum хорд — только
построчно 1D (и делаем построчно); linspace(0,t,n) == `arange(n)*step` с фиксацией
конца (0 расхождений); searchsorted(t,tt,'right')-1 == счётчик (t<=tt)-1.
"""
import os

import math
import numpy as np

from кисть.быстро import зажать                    # тот же clip, что в движке
from кисть.числа import _КОРОТКИЙ
from кисть import путь

ЧАНК = 4096          # точек сетки на пачку
СЛОИ = {'подмалёвок': 0, 'массы': 1, 'письмо': 2, 'акценты': 3}
ФОРМА_ПЛСКАЯ, ФОРМА_КРУГАЯ, ФОРМА_РАСТРЁП = 0, 1, 2


# ------------------------------------------------------------------ сетка обхода
СДВИГ = (0, 0)   # начало кропа на листе; пишет paint_bands перед покраской полосы.
               # (0, 0) — одиночный лист: фаза совпадает с np.arange(отступ, W, шаг)
               # бит в бит, золотые прогоны не двигаются.


def фаза(отступ, длина, сдвиг, шаг):
    """Старт локальной сетки полосы: глобальная точка (локальная + сдвиг) обязана
    лежать на сетке всего листа, т.е. ≡ отступ (mod шаг). Полосы сходятся фазами,
    стык перестаёт быть сдвигом решётки — на тонкой сетке мазков это и был шов.

    При сдвиге 0 (одиночный лист) это ровно np.arange(отступ, длина, шаг).
    """
    k = math.ceil(max(0.0, сдвиг - отступ) / шаг - 1e-9)
    return np.arange(отступ + шаг * k - сдвиг, длина, шаг)


def сетка(W, H, отступ, шаг_x, шаг_y, ПОРЯДОК, ПОЛОС):
    """bx, by в порядке обхода — те же числа/порядок, что векторная часть
    `paint_copy2.обход` (дублирование сознательное: золотой путь не трогаем)."""
    xs = фаза(отступ, W, СДВИГ[0], шаг_x)
    ys = фаза(отступ, H, СДВИГ[1], шаг_y)
    nx, ny = len(xs), len(ys)
    n = nx * ny
    if ПОРЯДОК == 'полосы':
        c = max(1, min(ПОЛОС, nx))
        группы = [[kx + ky * nx for ky in range(ny) for kx in range(s * nx // c, (s + 1) * nx // c)]
                  for s in range(c)]
        порядок = np.array([g[t] for t in range(max(map(len, группы))) for g in группы if t < len(g)])
    elif ПОРЯДОК == 'черед' and n > 1:
        шаг = max(1, int(n * 0.6180339887))
        from math import gcd
        while gcd(шаг, n) != 1:
            шаг += 1
        порядок = (np.arange(n) * шаг) % n
    else:
        порядок = np.arange(n)
    return xs[порядок % nx], ys[порядок // nx]


def _индексы(v, макс):
    """round-half-even + clamp — те же целые, что `paint_copy2.okr` (банк. округление
    с обеих сторон; сверено стендом на боевых координатах)."""
    return np.clip(np.round(v).astype(np.intp), 0, макс)


# ------------------------------------------------------------------ streamline RK2
def _rk2(ang, x0, y0, шаг, капы, знак):
    """RK2 поля для всех мазков чанка (кап[i] — максимум итераций, знак ±1).
    (cnt, Xs, Ys): cnt[i] — записанные append-точки; Xs,Ys — арены недожиттеренных
    позиций, слот мазка i: [i*(кап+1) .. +cnt[i]). Те же числа, что построчный
    streamline: та же арифметика в том же порядке (умножение *знак и *шаг/2 —
    те же две операции, что `dx = np.cos(a0)*sign; x + dx*шаг/2`)."""
    H, W = ang.shape
    m = len(x0)
    кап = int(капы.max()) if m else 0
    Xs = np.empty(m * (кап + 1), np.float64)
    Ys = np.empty(m * (кап + 1), np.float64)
    x = np.array(x0, np.float64)
    y = np.array(y0, np.float64)
    cnt = np.zeros(m, np.int64)
    жив_ = np.ones(m, bool)                          # оригинал: первый выход = break
    метка = np.arange(m, dtype=np.int64) * (кап + 1)
    for i in range(кап):
        a0 = ang[_индексы(y, H - 1), _индексы(x, W - 1)]
        x2 = x + (np.cos(a0) * знак * шаг) / 2
        y2 = y + (np.sin(a0) * знак * шаг) / 2
        a1 = ang[_индексы(y2, H - 1), _индексы(x2, W - 1)]
        x = x + np.cos(a1) * знак * шаг
        y = y + np.sin(a1) * знак * шаг
        жив_ &= (x >= 0) & (x < W) & (y >= 0) & (y < H)
        ok = (cnt < капы) & жив_
        pos = метка + cnt
        Xs[pos[ok]] = x[ok]
        Ys[pos[ok]] = y[ok]
        cnt[ok] += 1
        if not (cnt < капы).any():
            break
    return cnt, Xs, Ys


# ------------------------------------------------------------------ путь.жест, пакет
def _жест_batch(P, Q, lens, Ws, нажимы, rвх, rт1, rт2):
    """Пакетный путь.жест(вид='остановка').
    Вход: арены P,Q (f64) опорных точек, мазок i = [off_i, off_i+lens_i));
    Ws, нажимы — ширины и нажимы; rвх/rт1/rт2 — по жребию на мазок (тот же
    порядок, что `_жест`: вх, тело×2).
    Выход: (out (Σn_i,4) f64, nout (m,) int) — строки ядра, побитово равные
    `путь._жест(ctrl_i, Ws_i, 'остановка', rng, нажимы_i)` на тех же жребиях.
    degenerate-строки (dedup → 1 точка) воспроизводят ранний выход `_осевая`.
    """
    m = len(lens)
    if m == 0:
        return np.empty((0, 4)), np.zeros(0, np.int64)
    off = np.concatenate([[0], np.cumsum(lens)])
    nmax = int(lens.max())
    j = np.arange(nmax)
    собери = off[:-1][:, None] + np.minimum(j[None, :], (lens - 1)[:, None])
    Pp = P[собери]
    Qp = Q[собери]

    # --- dedup (формула _осевая) и сжатие kept-точек к началу строки -------------
    keep = np.zeros((m, nmax), np.int64)
    keep[:, 0] = 1
    keep[:, 1:] = np.hypot(Pp[:, 1:] - Pp[:, :-1], Qp[:, 1:] - Qp[:, :-1]) > 1e-6
    kl = keep.sum(1)
    deg = kl == 1
    # compact-строки: kept-точки сдвигаются к началу (стабильная сортировка по «вычеркнута»),
    # паддинг — дубли хвоста (хорды паддинга = 0, endpoint-формулы не видят швов)
    rм = np.arange(m)
    пор = np.argsort(keep == 0, axis=1, kind='stable')
    kP = np.take_along_axis(Pp, пор, 1)
    kQ = np.take_along_axis(Qp, пор, 1)
    kP = np.where(np.arange(nmax)[None, :] < kl[:, None], kP, kP[rм, kl - 1][:, None])
    kQ = np.where(np.arange(nmax)[None, :] < kl[:, None], kQ, kQ[rм, kl - 1][:, None])

    # --- хорды/t по сжатым (формулы _осевая) -------------------------------------
    with np.errstate(invalid='ignore'):
        хр = np.hypot(kP[:, 1:] - kP[:, :-1], kQ[:, 1:] - kQ[:, :-1])   # (m, nmax-1)
    tс = np.concatenate([np.zeros((m, 1)),
                         np.add.accumulate(np.sqrt(хр), axis=1)], axis=1)   # (m, nmax)
    tinf = np.where(j[None, :] < kl[:, None], tс, np.inf)

    # n_i = max(8, int(хорды.sum())+2) — pairwise-sum построчно 1D (только так побитово)
    nrow = np.array([int(хр[i, :kl[i] - 1].sum()) + 2 if kl[i] > 1 else 1 for i in range(m)],
                    np.int64)
    np.maximum(nrow, 8, out=nrow, where=~deg)
    nrow[deg] = 1
    offq = np.concatenate([[0], np.cumsum(nrow)])
    NQ = int(offq[-1])
    nqmax = int(nrow.max())

    # --- tt = linspace(0, L, n) формулой (стенд: 0 расхождений) ------------------
    jloc = np.arange(NQ) - np.repeat(offq[:-1], nrow)
    Lт = np.repeat(tс[np.arange(m), kl - 1], nrow)
    step = np.repeat(tс[np.arange(m), kl - 1] / np.where(nrow > 1, nrow - 1, 1), nrow)
    tt = jloc * step
    край = jloc == np.repeat(nrow - 1, nrow)
    tt[край] = Lт[край]

    # --- индексы сегментов: i = #{t_валид <= tt} - 1, clip [0, kl-2] -------------
    tt2d = np.full((m, nqmax), np.inf)
    v2 = np.arange(nqmax)[None, :] < nrow[:, None]
    tt2d[v2] = tt
    ii = np.empty((m, nqmax), np.int64)
    Ш = 256
    for a in range(0, m, Ш):
        b = min(a + Ш, m)
        cnts = (tinf[a:b, None, :] <= tt2d[a:b, :, None]).sum(2) - 1
        ii[a:b] = np.clip(cnts, 0, np.maximum(kl[a:b, None] - 2, 0))
    ii1 = np.minimum(ii + 1, np.maximum(kl[:, None] - 1, 0))

    # --- касательные (формула _эрмит m[] по сжатой строке) -----------------------
    mm = np.zeros((m, nmax, 2))
    with np.errstate(divide='ignore', invalid='ignore'):
        if nmax > 2:
            dtan = tс[:, 2:] - tс[:, :-2]
            mm[:, 1:-1, 0] = (kP[:, 2:] - kP[:, :-2]) / dtan
            mm[:, 1:-1, 1] = (kQ[:, 2:] - kQ[:, :-2]) / dtan
        if nmax > 1:
            mm[:, 0, 0] = (kP[:, 1] - kP[:, 0]) / (tс[:, 1] - tс[:, 0])
            mm[:, 0, 1] = (kQ[:, 1] - kQ[:, 0]) / (tс[:, 1] - tс[:, 0])
            mm[:, -1, 0] = (kP[:, -1] - kP[:, -2]) / (tс[:, -1] - tс[:, -2])
            mm[:, -1, 1] = (kQ[:, -1] - kQ[:, -2]) / (tс[:, -1] - tс[:, -2])
    р1 = np.nonzero(~deg)[0]
    if len(р1):
        e = kl[р1] - 1
        mm[р1, e, 0] = (kP[р1, e] - kP[р1, e - 1]) / (tс[р1, e] - tс[р1, e - 1])
        mm[р1, e, 1] = (kQ[р1, e] - kQ[р1, e - 1]) / (tс[р1, e] - tс[р1, e - 1])

    # --- Q = эрмитовы значения (формула _эрмит) ----------------------------------
    Pk2 = np.stack([kP, kQ], axis=2)
    i0 = ii[:, :, None]
    i1 = ii1[:, :, None]
    h0 = np.take_along_axis(tс, ii, 1)
    hh = np.take_along_axis(tс, ii1, 1) - h0
    s = ((tt2d - h0) / hh)[:, :, None]
    s2, s3 = s * s, s * s * s
    Qvals = ((2 * s3 - 3 * s2 + 1) * np.take_along_axis(Pk2, i0, 1)
             + (s3 - 2 * s2 + s) * hh[:, :, None] * np.take_along_axis(mm, i0, 1)
             + (-2 * s3 + 3 * s2) * np.take_along_axis(Pk2, i1, 1)
             + (s3 - s2) * hh[:, :, None] * np.take_along_axis(mm, i1, 1))
    Qa = Qvals[v2]
    if deg.any():                                    # ранний выход _осевая: Q = точка 0
        рd = np.nonzero(np.repeat(deg, nrow))[0]
        Qa[рd, 0] = P[off[:-1][deg]]
        Qa[рd, 1] = Q[off[:-1][deg]]

    # --- s: pad-accumulate hypot(diff Q) (== построчный cumsum, стенд) -----------
    dq0 = np.zeros(NQ)
    if NQ > 1:
        d = np.diff(Qa, axis=0)
        hq = np.hypot(d[:, 0], d[:, 1])
        нешов = np.ones(NQ - 1, bool)
        нешов[offq[1:-1] - 1] = False
        dq0[1:] = np.where(нешов, hq, 0.0)
    cols = np.arange(nqmax - 1)[None, :]
    dp = np.zeros((m, nqmax - 1))
    valid = cols < (nrow - 1)[:, None]
    src = offq[:-1][:, None] + cols + 1
    dp[valid] = dq0[src[valid]]
    sp = np.concatenate([np.zeros((m, 1)), np.add.accumulate(dp, axis=1)], axis=1)
    Lrow = sp[np.arange(m), nrow - 1]

    # --- хвост «остановка» (формулы путь._жест, векторно) ------------------------
    Wm = Ws[:, None]
    Lm = Lrow[:, None]
    with np.errstate(divide='ignore', invalid='ignore'):
        вх = np.maximum((0.5 + 1.2 * rвх[:, None]) * Wm, 6.0)
        длин = np.minimum(вх, 0.32 * Lm)
        кор = Lm < _КОРОТКИЙ[0] * Wm
        ккор = np.minimum((_КОРОТКИЙ[0] - Lm / Wm) / (_КОРОТКИЙ[0] - _КОРОТКИЙ[1]), 1.0)
        вх2 = длин + (np.minimum(длин, _КОРОТКИЙ[2] * Wm) - длин) * ккор * ккор
        вхf = np.where(кор, вх2, длин)
        a = зажать(sp / np.maximum(вхf, 1e-6), 0.0, 1.0)
        a = a * a * (3 - 2 * a)
        тело = 1.0 + 0.07 * np.sin(sp / np.maximum(Lm, 1.0)
                                   * (2.0 + 3.0 * rт1[:, None]) + 6.28 * rт2[:, None])
        d_ = Lm - sp
        тормоз = np.minimum(0.6 * Wm, 0.4 * Lm)
        b = зажать(d_ / 2.0, 0.0, 1.0)
        b = b * (1.0 + 0.3 * (1.0 - зажать(d_ / тормоз, 0, 1)) ** 2)
        p = зажать(нажимы[:, None] * a * b * тело, 0.0, 1.0)
        vv = 0.06 + 0.94 * зажать(d_ / тормоз, 0, 1) ** 1.5
    dt2 = np.zeros((m, nqmax))
    dt2[:, 1:] = np.diff(sp, axis=1) / vv[:, 1:]

    out = np.empty((NQ, 4))
    out[:, :2] = Qa
    out[:, 2] = p[v2]
    out[:, 3] = dt2[v2]
    return out, nrow


# ------------------------------------------------------------------ пачка (R2 §2.1)
def пачка_собери(npts, ptsoff, арена, brush_ix, кисти, краски, load, layer_ix, win,
                 px_на_мм, flags=None):
    """SoA-пачка описаний мазков — замороженный формат R2 (раздел 2.1 R2_плана).
    dtype зафиксированы: pts — f64-арена точек ПОСЛЕ путь.жест (c=4: x,y,нажим,dt);
    краски — с исходным dtype (u8 rgb — что возвращает тон_скаляр; разбор_цвет/
    доли R2 делает на потреблении, контракт «исходный dtype» соблюдён); seed u64 —
    в R1-пути сид мазка назначает движок при рождении, поле зарезервировано нулями
    (журнал не меняется); load (m,3) f64 = ровно, нагрузка, нажим; win (m,4) i64 =
    окно листа; кисти — таблица кадров (объектов) под brush_ix."""
    m = len(npts)
    return dict(
        n_pts=np.asarray(npts, np.uint32),
        pts_off=np.asarray(ptsoff, np.uint32),
        pts=np.ascontiguousarray(арена, np.float64),
        brush_ix=np.asarray(brush_ix, np.uint16),
        кисти=кисти,
        paint=np.asarray(краски),
        seed=np.zeros(m, np.uint64),
        flags=(np.zeros(m, np.uint32) if flags is None else np.asarray(flags, np.uint32)),
        load=np.asarray(load, np.float64),
        layer_ix=np.asarray(layer_ix, np.uint16),
        win=np.asarray(win, np.int64),
        px_на_мм=np.float64(px_на_мм),
    )


# ------------------------------------------------------------------ прогон этапа
def _окр(v, макс):
    """Тот же okr, что в paint_copy2: round-half-even + clamp (скаляр, без numpy)."""
    i = round(v)
    return макс if i > макс else (0 if i < 0 else i)


def прогнать(h, rng, pool, W, H, bx, by, шx, шy, разброс, col, ang, coh, mag, cfg,
             РОВНО, px_на_мм=8.0, пачки_сюда=None):
    """Этап-поставщик (этапы 2–4): чанки точек, фазы A/B/C (docstring модуля).

    cfg — SimpleNamespace:
      кисти, формы — список кистей этапа и флаги ФОРМА_* параллельно им;
      выбор(c2, m2) -> int-индекс кисти; нажим(c2) -> f32 нажим (векторные);
      LT   — f32-таблица L streamline по mag/coh (этапы 2–3) или None (акценты:
             L = int(2+4*жребий), перед знаком жребий проверки hit<0.30);
      g3   — (порог_c, порог_m) гейта письма или None;
      hit  — bool-маска акцентов (тёмные/светлые/края) или None;
      тон=(dL,dT), шаг, слой, нагрузка, ровно, объект.

    Поток rng: блок B = rng.random(Bcap) с позиции чанка; жребии точки i — срез
    B[base_i:base_i+4+extra_i], base_i считает последовательный цикл по точкам
    (потребление extra_i известно из геометрии — число append-точек k_i; у акцентов
    ещё жребий проверки/L). В конце чанка стрим возвращается снимком и advance(b).
    Число k_i: быстрое («круг радиуса L·шаг целиком в холсте» => k=L) или
    поштучный RK2-счёт тригонометрией из f32-таблиц (cos(ang)*шаг/2 и *шаг — те же
    f32-значения, что dx,dy скалярного streamline, домноженные на точный ±1).
    """
    n_мазков = 0
    пачки = [] if пачки_сюда is None else пачки_сюда
    Hm, Wm = ang.shape
    Hm1, Wm1 = Hm - 1, Wm - 1
    dL, dT = cfg.тон
    шаг = cfg.шаг
    LT, g3, hit = getattr(cfg, 'LT', None), getattr(cfg, 'g3', None), getattr(cfg, 'hit', None)
    акц = LT is None
    ровно_иш = cfg.ровно
    if ровно_иш is not None and РОВНО != 1.0:
        ровно_иш = min(1.0, ровно_иш * РОВНО) or None
    # f32-таблицы RK2 (== dx,dy streamline после точного *±1; стенд unit_bitwise)
    C1 = np.cos(ang) * шаг / 2                       # f32: cos(a)*шаг/2
    S1 = np.sin(ang) * шаг / 2
    C2 = np.cos(ang) * шаг
    S2 = np.sin(ang) * шаг
    скр = type(rng.bit_generator)()                  # path_rng через advance
    Lмакс = 7 if LT is None else int(np.ceil(float(np.nanmax(LT)))) + 1
    Бкап = 4 * ЧАНК + ЧАНК * (10 + 2 * Lмакс + (2 if акц else 0))
    for a in range(0, len(bx), ЧАНК):
        # ---- фаза A: последовательный проход по точкам (смета стрима + геометрия)
        снимок = rng.bit_generator.state
        if снимок['has_uint32']:
            # advance(N) проматывает LCG на N шагов и кэш uint32 не проигрывает, а
            # rng.random() его первым double съест. Молча разматывать стрим нельзя:
            # сдвинулся бы весь лист, а не один мазок.
            raise AssertionError(
                'поставщик: у главного rng остался кэш uint32 — смета чанка перестала '
                'соответствовать потоку (кто-то стал тянуть из него целые числа)')
        C = min(ЧАНК, len(bx) - a)
        B = rng.random(Бкап)
        BL = B.tolist()
        Bx, By = bx[a:a + C].tolist(), by[a:a + C].tolist()
        base_ = []                                   # смещение жребиев точки в BL
        k_ = []                                      # append-точек (>=1 => мазок)
        xs_, ys_ = [], []
        L_ = []
        b = 0
        for idx in range(C):
            base = b
            x = Bx[idx] + (BL[b] - 0.5) * шx * 0.5
            y = By[idx] + (BL[b + 1] - 0.5) * шy * 0.5
            xs = x + (BL[b + 2] - 0.5) * разброс
            ys = y + (BL[b + 3] - 0.5) * разброс
            b += 4
            if hit is not None:                      # акценты: маска int()-усечением
                xi = int(xs)
                xi = Wm1 if xi > Wm1 else (0 if xi < 0 else xi)
                yi = int(ys)
                yi = Hm1 if yi > Hm1 else (0 if yi < 0 else yi)
                if not hit[yi, xi]:
                    continue
                if BL[b] >= 0.30:
                    b += 1
                    continue
                b += 1
                L = int(2 + 4 * BL[b])
                b += 1
            else:
                iy = _окр(ys, Hm1)
                ix = _окр(xs, Wm1)
                if g3 is not None and not (coh[iy, ix] > g3[0] or mag[iy, ix] > g3[1]):
                    continue
                L = int(LT[iy, ix])
            sgn = 1.0 if BL[b] < 0.5 else -1.0
            b += 1
            # ---- k: быстрое или поштучный RK2-счёт ------------------------------
            rr = (L + 0.5) * шаг * 1.00001 + 1.0
            if xs >= rr and xs < Wm - rr and ys >= rr and ys < Hm - rr:
                k = L
            else:
                k = 0
                px, py = xs, ys
                for _ in range(L):
                    iy0 = _окр(py, Hm1)
                    ix0 = _окр(px, Wm1)
                    # float() явен: `py + sgn*C1[...]` без него по NEP-50 даёт float32
                    # (python-float слабый), а золотой streamline и _rk2 ведут траекторию
                    # в float64 (база np.float64 + f32-шаг → f64). На y~1700 f32-квант 1.2e-4
                    # иногда переводит округление индекса поля через .5 — счёт уезжал на ±1
                    # (полосный 2800, assert «счёт k vs RK2»). float(f32) == f64-значение шага.
                    x2 = px + float(sgn * C1[iy0, ix0])
                    y2 = py + float(sgn * S1[iy0, ix0])
                    iy1 = _окр(y2, Hm1)
                    ix1 = _окр(x2, Wm1)
                    px = px + float(sgn * C2[iy1, ix1])
                    py = py + float(sgn * S2[iy1, ix1])
                    if not (0 <= px < Wm and 0 <= py < Hm):
                        break
                    k += 1
            base_.append(base)
            k_.append(k)
            xs_.append(xs)
            ys_.append(ys)
            L_.append(L)
            b += 2 * k + 2
            if k >= 1:
                b += 3
        съедено = b
        if съедено > Бкап:
            # смета не влезла в блок: новый жест/гейт ест больше жребиев, чем формула
            # Бкап выше. Без this raise IndexError был бы менее внятным.
            raise AssertionError('поставщик: смета %d > бюджет чанка %d — пересчитайте Бкап'
                                 % (съедено, Бкап))
        # ---- фаза B: векторная сборка годных (k>=1) чанка -----------------------
        m0 = len(k_)
        if m0 == 0:
            bg = rng.bit_generator
            bg.state = снимок
            bg.advance(съедено)
            continue
        kа = np.asarray(k_, np.int64)
        baseа = np.asarray(base_, np.int64)
        Lа = np.asarray(L_, np.int64)
        xsа = np.asarray(xs_)
        ysа = np.asarray(ys_)
        с = np.nonzero(kа >= 1)[0]                   # lay: len(path)<2 — мазка нет
        if len(с) == 0:
            bg = rng.bit_generator
            bg.state = снимок
            bg.advance(съедено)
            continue
        kk = kа[с]
        lens = kk + 1
        # жребий знака: 4-й после base (акценты: за проверкой и L — +2)
        offзнак = baseа + (6 if акц else 4)
        plus = B[offзнак] < 0.5
        # позиции RK2-а с выбраным знаком — два векторных прогона, выбор по жребию
        cntP, XP, YP = _rk2(ang, xsа, ysа, шаг, Lа, +1.0)
        cntM, XM, YM = _rk2(ang, xsа, ysа, шаг, Lа, -1.0)
        кап = int(Lа.max())
        if np.any(np.where(plus, cntP, cntM)[с] != kk):
            bad = int(np.nonzero(np.where(plus, cntP, cntM)[с] != kk)[0][0])
            u = int(с[bad])
            raise AssertionError('поставщик: счёт k не совпал с векторным RK2: u=%d k=%d cntP=%d '
                                 'cntM=%d L=%d sgn=%+d x=%.6f y=%.6f холст=%dx%d'
                                 % (u, kk[bad], cntP[u], cntM[u], Lа[u],
                                    1 if plus[u] else -1, xsа[u], ysа[u], Wm, Hm))
        offc = np.concatenate([[0], np.cumsum(lens)])
        NC = int(offc[-1])
        jloc = np.arange(NC) - np.repeat(offc[:-1], lens)
        старт = jloc == 0
        app = np.where(старт, 0, jloc - 1)
        слот = np.repeat(с, lens) * (кап + 1) + app
        плx = np.repeat(plus[с], lens)
        Xa = np.where(плx, XP[слот], XM[слот])
        Ya = np.where(плx, YP[слот], YM[слот])
        offjit = offзнак[с] + 1                      # жребии джиттера: за знаком
        jx = np.repeat(offjit, lens) + 2 * app
        ctrlX = np.where(старт, np.repeat(xsа[с], lens),
                         Xa + (B[jx] - 0.5) * шаг * 0.15)
        ctrlY = np.where(старт, np.repeat(ysа[с], lens),
                         Ya + (B[jx + 1] - 0.5) * шаг * 0.15)
        mid = offc[:-1] + lens // 2
        miy, mix = _индексы(ctrlY[mid], Hm1), _индексы(ctrlX[mid], Wm1)
        базacol = col[miy, mix]                      # (m0,3) f32
        # «Светлое кольцо» (правило движка 04.12) в пакетном пути. Точки берём те же,
        # что и поштучный этап: path[::max(1, len//6)][:7]. Под включённым правилом
        # побитового равенства двух путей всё равно нет: пропуск мазка сдвигает очередь
        # случайных чисел (проверено 04.12, у вектора свой золотой лист). Ровность путей —
        # свойство ВЫКЛЮЧЕННОГО правила (--кольцо 0), и она не должна ломаться здесь.
        коль_карта = getattr(cfg, 'коль', None)
        грязь = None
        if коль_карта is not None:
            ш7 = np.maximum(1, lens // 6)
            отс = np.arange(7)[None, :] * ш7[:, None]
            годн = отс < lens[:, None]
            инд = offc[:-1][:, None] + np.minimum(отс, lens[:, None] - 1)
            кй, кx = _индексы(ctrlY[инд], Hm1), _индексы(ctrlX[инд], Wm1)
            # сумма в float64 — как np.mean по 7 float32-значениям в поштучном пути (у
            # numpy аккумулятор float64); иначе доля расходилась бы в последнем бите
            доля = (коль_карта[кй, кx].astype(np.float64) * годн).sum(1) / np.maximum(1, годн.sum(1))
            грязь = доля > getattr(cfg, 'коль_порог', 0.0)
            _лог = os.environ.get('KIST_КОЛЬЦО_ЛОГ')
            if _лог:
                with open(_лог, 'a', encoding='utf-8') as _ф:
                    _ф.write('пачка %d/%d\n' % (int(грязь.sum()), len(грязь)))
            if getattr(cfg, 'коль_режим', 'пропуск') == 'цвет':
                окр_карта = getattr(cfg, 'окр', None)
                if окр_карта is not None:
                    базacol = np.where(грязь[:, None], окр_карта[miy, mix], базacol)
                грязь = None
        берём = np.ones(len(с), bool) if грязь is None else ~грязь
        offton = offjit + 2 * kk                    # сразу за последним джиттером
        rj = B[offton]
        rw = B[offton + 1]
        o = np.empty((len(с), 3), np.float32)
        o[:, 0] = np.clip(базacol[:, 0].astype(np.float64) + (rj - 0.5) * 2 * dL
                          + (rw - 0.5) * 2 * dT, 0.0, 1.0).astype(np.float32)
        o[:, 1] = np.clip(базacol[:, 1].astype(np.float64) + (rj - 0.5) * 2 * dL,
                          0.0, 1.0).astype(np.float32)
        o[:, 2] = np.clip(базacol[:, 2].astype(np.float64) + (rj - 0.5) * 2 * dL
                          - (rw - 0.5) * 2 * dT, 0.0, 1.0).astype(np.float32)
        цвет = ((o * 255.0) + 0.5).astype(np.uint8)
        offжест = offton + 2
        rвх = B[offжест]
        rт1 = B[offжест + 1]
        rт2 = B[offжест + 2]
        iy2, ix2 = _индексы(ysа[с], Hm1), _индексы(xsа[с], Wm1)
        c2, m2 = coh[iy2, ix2], mag[iy2, ix2]
        brIx = cfg.выбор(c2, m2)
        Ws = np.array([cfg.кисти[b_].ширина for b_ in brIx], np.float64)
        нажимы = np.broadcast_to(np.asarray(cfg.нажим(c2)), (len(с),))
        out, nrow = _жест_batch(ctrlX, ctrlY, lens, Ws, нажимы, rвх, rт1, rт2)
        # стрим — на фактический расход чанка
        bg = rng.bit_generator
        bg.state = снимок
        bg.advance(съедено)
        # ---- фаза C: журнал-поля/Ход/пул/мазок, поштучно в том же порядке --------
        таблица_кистей = []
        таблица_ix = {}
        offq2 = np.concatenate([[0], np.cumsum(nrow)])
        brush_ixs = []
        проч = 0
        скр.state = снимок
        for u, i in enumerate(с):
            if not берём[u]:
                continue                    # «светлое кольцо»: мазок не ставим
            target = int(offжест[u])
            скр.advance(target - проч)
            проч = target
            ст = скр.state
            br = cfg.кисти[brIx[u]]
            if pool is not None:
                br_use = pool.взять(br, xsа[i], ysа[i])
            else:
                br_use = br
            ключ = id(br_use)
            bx_ = таблица_ix.get(ключ)
            if bx_ is None:
                bx_ = таблица_ix[ключ] = len(таблица_кистей)
                таблица_кистей.append(br_use)
            brush_ixs.append(bx_)
            ctrlview = np.stack([ctrlX[offc[u]:offc[u + 1]],
                                 ctrlY[offc[u]:offc[u + 1]]], axis=1)
            row = out[offq2[u]:offq2[u + 1]]
            поля0 = {'path_rng': [ст['state']['state'], ст['state']['inc'],
                                  ст['has_uint32'], ст['uinteger']]}
            поля = путь._поля_хода(ctrlview, Ws[u], нажимы[u], None, 'остановка', поля0)
            ход = путь._с_ходом(row, поля)
            h.мазок(ход, tuple(цвет[u]), br_use, слой=cfg.слой, нагрузка=cfg.нагрузка,
                    ровно=ровно_иш, объект=cfg.объект)
            n_мазков += 1
        # в пачку идут те же мазки, что и в фазу C (номера строк арены остаются
        # абсолютными: ptsoff/npts берём для выживших, арену не перекладываем)
        пачки.append(пачка_собери(
            npts=nrow[берём], ptsoff=offq2[:-1][берём], арена=out,
            brush_ix=brush_ixs,
            кисти=таблица_кистей,
            краски=цвет[берём], load=np.column_stack([
                np.full(len(с), ровно_иш if ровно_иш is not None else np.nan),
                np.full(len(с), cfg.нагрузка),
                np.asarray(нажимы, np.float64)])[берём],
            layer_ix=np.full(len(с), СЛОИ[cfg.слой])[берём],
            win=np.tile((0, 0, W, H), (len(с), 1))[берём],
            px_на_мм=px_на_мм,
            flags=np.array([cfg.формы[b_] for b_ in brIx], np.uint32)[берём],
        ))
    return n_мазков, пачки
