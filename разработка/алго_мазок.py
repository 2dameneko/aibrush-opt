# -*- coding: utf-8 -*-
"""Аудит АЛГОРИТМИЧЕСКОЙ сложности тела мазка: утилизация области вычислений, не время.

Время тела мазка уже размечено (`PLAN_STROKE_RUN.md` §2–3, `SPEED.md`); здесь меряется ДРУГОЕ —
сколько ПИКСЕЛЕЙ/ЭЛЕМЕНТОВ каждая стадия проходит против сколько надо по задаче:

    рамка мазка bh×bw   против   площади следа (ненулевых)   против   нужного окна (bbox следа ⊕ радиус)
    сетка splat 4·bw·bh против    отсчётов n×9
    (N, nr) / (ns+1)    против    ненулевых контактов / непустых щелей
    dense Y (M,K)       против    реально используемых строк

Инструмент — monkey-patch измерителей ПОСЛЕ `native.поставить()` (латается то, что реально стоит
в модуле, включая обвязки Rust-ядер). Поведение не меняется: обёртки прозрачны, снимки — только
чтение (bbox/счётчики). Один прогон рецепта 700 px, seed 5, этапы 1234, --fast.

    python алго_мазок.py            # прогон + таблица + out/algo_mazok_700.json
    python алго_мазок.py report     # разобрать сохранённый json без прогона

Артефакты: out/algo_mazok_<side>.json, печать таблицы «место → размер области → полезная доля».
"""
import argparse
import json
import os
import sys
import time

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
ДВИЖОК = os.path.join(os.path.dirname(ЗДЕСЬ), 'движок')
ШИМ = os.path.join(ЗДЕСЬ, 'windll_patch')
for p in (ЗДЕСЬ, ДВИЖОК, ШИМ):
    if p not in sys.path:
        sys.path.insert(0, p)

ИСТОЧНИК = os.path.join(ЗДЕСЬ, 'out', 'source',
                        '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')

# ───────────────────────────────── контекст прогона
МАЗКИ = []            # по записи на мазок: {seq, этап, W, t_мс, ...вклад стадий}
ТЕКУЩИЙ = None        # запись текущего мазка
ТЕКУЩИЙ_ЭТАП = ['?']
ВНЕ = {}              # вызовы вне мазка (другие пути движка): имя → счётчики
РАМКА = {}            # site → {зовы, px, px_полезно} — агрегат по СТАДИИ, не по мазку


def _bb(m):
    """bbox маски: (площадь, h, w) или None; 2 прохода над массивом."""
    ys = np.flatnonzero(m.any(axis=1))
    if not len(ys):
        return None
    xs = np.flatnonzero(m.any(axis=0))
    return (len(ys) * len(xs), ys[-1] - ys[0] + 1, xs[-1] - xs[0] + 1)


def _bb_win(m, h, w, d):
    """Площадь окна: bbox маски, раздвинутый на d px (в пределах кадра). Пустая — 0."""
    bb = _bb(m)
    if bb is None:
        return 0
    _, hh, ww = bb
    return min(hh + 2 * d, h) * min(ww + 2 * d, w)


def _s(имя):
    """Счётчик стадии-агрегата (по областям, независимо от мазка)."""
    return РАМКА.setdefault(имя, {'зовы': 0, 'px': 0, 'px_use': 0, 'доп': {}})


def _acc(имя, px, px_use, **доп):
    r = _s(имя)
    r['зовы'] += 1
    r['px'] += int(px)
    r['px_use'] += int(px_use)
    for k, v in доп.items():
        r['доп'][k] = r['доп'].get(k, 0) + (v if np.isscalar(v) else int(np.sum(v)))


def _put(**кв):
    if ТЕКУЩИЙ is not None:
        for k, v in кв.items():
            if v is not None:
                ТЕКУЩИЙ[k] = v


def _measure(ф, имя, снимок):
    """Обёртка-измеритель: снимок() вызывается НА АРГУМЕНТАХ до вызова ф (только чтение)."""
    def об(*а, **к):
        try:
            снимок(*а, **к)
        except Exception:
            pass
        return ф(*а, **к)
    об.__name__ = getattr(ф, '__name__', имя)
    об.измеритель = True
    return об


# ───────────────────────────────── снимки стадий (только чтение аргументов)
Ч = None


# --- `_ровнять` (нативная обвязка): кадр bh×bw против следа и нужного окна
def _снимок_ровнять(V, цвет, W, доля, тау, рядом=None, ц_рядом=None, трогает=None, след=None, краски=None):
    if ТЕКУЩИЙ is None or not isinstance(V, np.ndarray) or V.ndim != 2:
        return
    h, w = V.shape
    A = h * w
    плёнка = V > 0.0
    nплёнка = int(np.count_nonzero(плёнка))
    r = max(2, int(round(Ч._РОВНО * W)))
    rц = max(r, int(round(Ч._РОВНО_ТОН * W)))
    d = max(3 * r, 2 * rц) + 1                      # окно, при котором трижды/дважды-коробки точны внутри
    if рядом is not None and след is not None:
        м = плёнка | ((рядом > 0.69 * тау) & (след > 0.5))
    else:
        м = плёнка
    окно = _bb_win(м, h, w, d)
    _acc('ровнять:кадр', A, max(окно, nплёнка))
    _put(ров_зовы=1, ров_A=A, ров_след=nплёнка, ров_окно=окно, ров_вн=1 if краски is not None else 0)


# --- `_коробка`/`_коробка_цвет`: кто и по какой области зовёт, доля нуля
def _снимок_коробка(a, r):
    if ТЕКУЩИЙ is None:
        return
    sh = getattr(a, 'shape', ())
    px = int(np.prod(sh))
    nz = int(np.count_nonzero(a))
    _acc('коробка', px, nz, r=int(r))


def _снимок_коробка_цвет(a, r):
    if ТЕКУЩИЙ is None:
        return
    sh = getattr(a, 'shape', ())
    px = int(np.prod(sh))
    nz = int(np.count_nonzero(a))
    _acc('коробка_цвет', px, nz, r=int(r))


# --- `_рядом_с_плёнкой`: bool-кадр + 13 сдвигов по всему кадру
def _снимок_рядом(плёнка):
    if ТЕКУЩИЙ is None:
        return
    h, w = плёнка.shape
    _acc('рядом_с_плёнкой', h * w, _bb_win(плёнка, h, w, 2))


# --- `_сырое_ниже`: аллокация цв (bh,bw,3) на каждый мазок с нижними слоями
def _снимок_сырое(нижние, взять, сыр_h, Cо):
    if ТЕКУЩИЙ is None:
        return
    h, w = сыр_h.shape
    _acc('сырое_ниже', h * w * (3 if len(нижние) else 1), int(np.count_nonzero(сыр_h)))
    _put(низ_прошен=len(нижние))


# --- `_брызги2` / `_брызги_разом`: dense-сетка 4·bw·bh × K против n×9 отсчётов
def _снимок_брызги(xs, ys, bw, bh, веса, *д):
    if ТЕКУЩИЙ is None:
        return
    h, w = 2 * bh, 2 * bw
    n = len(xs)
    K = len(веса)
    _acc('брызги2:сетка', 4 * bw * bh * K, min(n * 9, 4 * bw * bh) * K)
    bbx = _bb_коорд(xs, ys, 2 * bw, 2 * bh)
    if bbx:
        _acc('брызги2:окно', 4 * bw * bh, bbx)
    _put(bw=bw, bh=bh, бр_n=n, бр_K=K, бр_окно=int(bbx))


def _bb_коорд(xs, ys, fw, fh):
    if not len(xs):
        return 0
    x0, x1 = np.floor(np.min(xs)).astype(int), np.ceil(np.max(xs)).astype(int)
    y0, y1 = np.floor(np.min(ys)).astype(int), np.ceil(np.max(ys)).astype(int)
    return max(0, min(x1, fw) - max(x0, 0) + 2) * max(0, min(y1, fh) - max(y0, 0) + 2)


def _снимок_брызги_out(рез, xs, ys, bw, bh, веса):
    nz = int(np.count_nonzero(рез[0]))
    _put(след_px=max(ТЕКУЩИЙ.get('след_px', 0), nz))


# --- `_сплошь`: добавные отсчёты; мера — len до/после
def _снимок_сплошь(xs, ys, веса, X, Y, D, ii, jj):
    if ТЕКУЩИЙ is None:
        return
    _put(сплошь_n0=len(ii), сплошь_D=int(np.prod(D.shape)))
    _сплошь.вход = len(xs)


def _снимок_сплошь_out(рез):
    if ТЕКУЩИЙ is None or not hasattr(_сплошь, 'вход'):
        return
    _put(сплошь_доб=len(рез[0]) - _сплошь.вход)


# --- `_зона_кома`: bh×bw на входе, окно конца хода на выходе
def _снимок_зона(ком, D, Xл, Yл, u, bh, bw, W, V):
    if ТЕКУЩИЙ is None:
        return
    _зона.кадр = bh * bw
    _put(зона_кадр=bh * bw, зона_ряд=int(D.shape[0]))


def _снимок_зона_out(рез):
    if ТЕКУЩИЙ is None or not hasattr(_зона, 'кадр'):
        return
    px = _зона.кадр
    use = 0 if рез is None else int(рез[2].size)
    _acc('зона_кома', px, use)
    _put(зона_окно=use)


# --- `_кромка` (scipy EDT по кадру), `_разровнять` (коробки по кадру), `_несёт_сырость`,
#     `_вмешать`, `_рельеф_плёнки`, `_сомкнуть`, `_осел`, `_текучая` — всё по bh×bw
def _снимок_кромка(V_р, разбавитель, недолив=None):
    if ТЕКУЩИЙ is None:
        return
    h, w = V_р.shape
    м = V_р > 0.0
    _acc('кромка:EDT', h * w, _bb_win(м, h, w, 2))
    _put(кромка=1)


def _снимок_разровнять(hо, wо, схо, Cо, Aо, wо_подв, трогает, *д):
    if ТЕКУЩИЙ is None:
        return
    h, w = hо.shape
    окно = _bb_win(трогает > 0.0, h, w, 16) * 8
    _acc('разровнять:кадр', h * w * 8, окно)   # 4 пары коробок r=8
    _put(разр=1, разр_окно=окно)


def _снимок_несёт(h_до, h_после, w, сх, C, A, вытерта=False):
    if ТЕКУЩИЙ is None:
        return
    пришло = h_после - h_до
    e = пришло > 0.0
    _acc('несёт_сырость', h_до.size, 0 if not e.any() else _bb_win(e, *h_до.shape, 16))


def _снимок_вмешать(V, вмешано, ц_нов, Cо, eps, *д):
    if ТЕКУЩИЙ is None:
        return
    h, w = V.shape
    nz = int(np.count_nonzero(V))
    _acc('вмешать', h * w * 3, max(nz, _bb_win(V > 0.0, h, w, 1) * 3) if вмешано is None else
         max(nz, _bb_win((V > 0.0) | (вмешано > 1e-5), h, w, 1) * 3))


def _снимок_рельеф(V, густо, бор):
    if ТЕКУЩИЙ is None:
        return
    h, w = V.shape
    дела = густо < Ч._БОР_РАСТЁК[1] and бор is not None
    _acc('рельеф_плёнки', h * w * (4 if дела else 0),
         _bb_win(V > 0.0, h, w, 4) * 4 if дела else 0)


def _снимок_сомкнуть(V_р, низ, сух, текуче, разбавитель=0.0):
    if ТЕКУЩИЙ is None:
        return
    h, w = V_р.shape
    _acc('сомкнуть', h * w, _bb_win((V_р > 0.0) & (сух > 0.0), h, w, 2))


def _снимок_осел(V, цвет, W, зона, одна=False):
    if ТЕКУЩИЙ is None:
        return
    _put(осел_кадр=V.size, осел_зона=0 if зона is None else int(зона[2].size))


# --- `срастание`: О(ns×nm) маски прядей, О(nr×N×nm) фолбэк суммы, цикл по ns+1 щелям
def _снимок_просвет_init(self, rng, с, липн, уход, густо, N, ds, W):
    if ТЕКУЩИЙ is None:
        return
    _снимок_просвет_init.было = (с.ns, len(с.прядь), N)


def _снимок_просвет_init_out(self):
    if ТЕКУЩИЙ is None or not hasattr(_снимок_просвет_init, 'было'):
        ns, nm, N = _снимок_просвет_init.было
        if getattr(self, 'есть', False):
            _acc('Просвет.__init__:пряди', ns * nm, nm)          # ns boolean-масок по nm гребней
            _acc('Просвет.__init__:перемычки', N * (ns + 1), N * (ns + 1))
        del _снимок_просвет_init.было


def _снимок_просвет_открыть(self, D, с, шир, тау_ds, задет=None):
    if ТЕКУЩИЙ is None or not getattr(self, 'есть', False):
        return
    г = с.гребень
    медл = not (np.all(np.diff(г) >= 0) and len(np.unique(г)) == с.nr)
    px = D.shape[0] * D.shape[1]
    _acc('Просвет.открыть', px, px,
         медленный=int(медл) * с.nr)      # фолбэк: nr boolean-масок × (N×nm)
    _put(откр_медл=int(медл))


def _снимок_просвет_в_растр(self, xs, ys, веса, с, *д):
    if ТЕКУЩИЙ is None or not getattr(self, 'есть', False):
        return
    нп = self.на_px
    живые = (нп > 0.0).any(axis=0)
    _acc('Просвет.в_растр', (с.ns + 1) * нп.shape[0], int(np.count_nonzero(нп)),
         пустые_q=int((с.ns + 1) - живые.sum()))
    _put(в_растр_щели=int(живые.sum()), в_растр_всего=int(с.ns + 1))


def _снимок_струи_init(self, rng, с, бор, N, ds, W, густо):
    if ТЕКУЩИЙ is None:
        return
    _снимок_струи_init.было = (N, с.nr)


def _снимок_струи_init_out(self):
    if ТЕКУЩИЙ is None or not hasattr(_снимок_струи_init, 'было'):
        N, nr = _снимок_струи_init.было
        if getattr(self, 'есть', False):
            nm = self.L.shape[1]
            _acc('Струи.доля:цикл_по_N', N * nr, N * nr, зовов_bincount=N)
            _put(струи_N=N)
        del _снимок_струи_init.было


def _снимок_край_на_месте(просят, V, h, подвижно, ц_нов, C):
    if ТЕКУЩИЙ is None:
        return
    h_, w_ = V.shape
    _acc('Край.на_месте', h_ * w_ * 3, _bb_win(просят > 1e-7, h_, w_, 1) * 3)


# ───────────────────────────────── латание
def поставить_измерители():
    from кисть import укладка, срастание
    н = 0

    def patch(мод, имя, снимок, out=None):
        nonlocal н
        ф = getattr(мод, имя, None)
        if ф is None or getattr(ф, 'измеритель', False):
            return
        в = _measure(ф, имя, снимок)
        if out is not None:
            в0 = в

            def об(*а, **к):
                r = в0(*а, **к)
                try:
                    out(r, *а, **к)
                except Exception:
                    pass
                return r
            об.__name__ = getattr(ф, '__name__', имя)
            об.измеритель = True
            в = об
        setattr(мод, имя, в)
        н += 1

    patch(укладка, '_ровнять', _снимок_ровнять)
    patch(укладка, '_коробка', _снимок_коробка)
    patch(укладка, '_коробка_цвет', _снимок_коробка_цвет)
    patch(укладка, '_рядом_с_плёнкой', _снимок_рядом)
    patch(укладка, '_сырое_ниже', _снимок_сырое)
    patch(укладка, '_брызги2', _снимок_брызги, _снимок_брызги_out)
    patch(укладка, '_сплошь', _снимок_сплошь, _снимок_сплошь_out)
    patch(укладка, '_зона_кома', _снимок_зона, _снимок_зона_out)
    patch(укладка, '_кромка', _снимок_кромка)
    patch(укладка, '_разровнять', _снимок_разровнять)
    patch(укладка, '_несёт_сырость', _снимок_несёт)
    patch(укладка, '_вмешать', _снимок_вмешать)
    patch(укладка, '_рельеф_плёнки', _снимок_рельеф)
    patch(укладка, '_сомкнуть', _снимок_сомкнуть)
    patch(укладка, '_осел', _снимок_осел)

    П, С, К = срастание.Просвет, срастание.Струи, срастание.Край
    ф = П.__init__
    П.__init__ = _measure(ф, 'Просвет.__init__', _снимок_просвет_init)
    б_и = П.__init__

    def и(self, *а, **к):
        б_и(self, *а, **к)
        try:
            _снимок_просвет_init_out(self)
        except Exception:
            pass
    П.__init__ = и
    н += 1
    П.__init__.измеритель = True
    ф = getattr(П, 'открыть')
    П.открыть = _measure(ф, 'Просвет.открыть', _снимок_просвет_открыть)
    н += 1
    П.открыть.измеритель = True
    ф = getattr(П, 'в_растр')
    П.в_растр = _measure(ф, 'Просвет.в_растр', _снимок_просвет_в_растр)
    н += 1
    П.в_растр.измеритель = True
    С.__init__ = _measure(С.__init__, 'Струи.__init__', _снимок_струи_init)
    б_с = С.__init__

    def с_(self, *а, **к):
        б_с(self, *а, **к)
        try:
            _снимок_струи_init_out(self)
        except Exception:
            pass
    С.__init__ = с_
    с_.измеритель = True
    н += 1
    нм = getattr(К.__dict__.get('на_месте'), '__func__', None)
    if нм is not None and not getattr(нм, 'измеритель', False):
        в = _measure(нм, 'Край.на_месте', _снимок_край_на_месте)
        в.измеритель = True
        К.на_месте = staticmethod(в)
        н += 1

    # корень: мазок + этапы
    import paint_copy2 as pc
    for i in range(len(pc.STAGES)):
        имя, fn = pc.STAGES[i]
        if getattr(fn, 'измеритель', False):
            continue
        def mk(имя, fn):
            def об(h, src, rng, W, H):
                ТЕКУЩИЙ_ЭТАП[0] = имя
                return fn(h, src, rng, W, H)
            об.измеритель = True
            return об
        pc.STAGES[i] = (имя, mk(имя, fn))
        н += 1

    родная = укладка.положить_мазок
    if not getattr(родная, 'измеритель', False):
        т = _мазок(родная)
        for имя_мод, м in list(sys.modules.items()):
            if имя_мод.startswith('кисть') and getattr(м, 'положить_мазок', None) is родная:
                setattr(м, 'положить_мазок', т)
        укладка.положить_мазок = т
        н += 1
    return н


class _мазок:
    def __init__(self, ф):
        self.ф = ф
        self.измеритель = True

    def __call__(self, *а, **кв):
        global ТЕКУЩИЙ
        к = а[3] if len(а) > 3 else кв.get('к')
        точки = а[1] if len(а) > 1 else кв.get('точки')
        rec = {'seq': len(МАЗКИ), 'этап': ТЕКУЩИЙ_ЭТАП[0], 'W': float(getattr(к, 'ширина', 0.0)),
              'точек': len(точки) if hasattr(точки, '__len__') else 0}
        т0 = time.perf_counter()
        пред, ТЕКУЩИЙ = ТЕКУЩИЙ, rec
        try:
            r = self.ф(*а, **кв)
        finally:
            rec['t_мс'] = (time.perf_counter() - т0) * 1e3
            ТЕКУЩИЙ = пред
        rec['следа_нет'] = r is None
        МАЗКИ.append(rec)
        return r


# ───────────────────────────────── прогон + разбор
def прогон(side, seed, stages):
    import native
    native.поставить()
    н = поставить_измерители()
    print('измерителей поставлено:', н, flush=True)
    import paint_copy2 as pc
    out = os.path.join(ЗДЕСЬ, 'out', '_algo_mazok')
    sys.argv = ['алго_мазок', '--src', ИСТОЧНИК, '--out', out, '--side', str(side),
                '--seed', str(seed), '--stages', stages, '--fast']
    т0 = time.perf_counter()
    pc.main()
    return time.perf_counter() - т0


def pct(a, q):
    return float(np.percentile(a, q)) if len(a) else 0.0


def разобрать(side):
    путь = os.path.join(ЗДЕСЬ, 'out', 'algo_mazok_%d.json' % side)
    с = json.load(open(путь, encoding='utf-8'))
    if not РАМКА:                              # режим report: рамки подгружаем из снимка
        РАМКА.update(json.load(open(путь.replace('.json', '_рамка.json'), encoding='utf-8'))['рамка'])
    М = с['мазки']
    живые = [m for m in М if not m.get('следа_нет') and m.get('bw')]
    print('мазков %d · со следом %d · прогон %.1f с' % (len(М), len(живые), с.get('прогон_с', 0)))

    # 1. кадр против следа — по этапам
    print('\n== кадр мазка (bh×bw) против следа и нужного окна ==')
    print('%-12s %6s %7s %9s %9s %9s %9s %7s %7s' %
          ('этап', 'мазков', 'W сред', 'кадр px', 'след px', 'отс bbox', 'ров окно', 'след/кадр', 'отс/кадр'))
    этапы = {}
    for m in живые:
        этапы.setdefault(m['этап'], []).append(m)
    for эт, ms in этапы.items():
        кадр = np.array([m['bw'] * m['bh'] for m in ms], float)
        след = np.array([m.get('след_px', 0) for m in ms], float)
        отс = np.array([m.get('бр_окно', m['bw'] * m['bh']) for m in ms], float)
        р = [m for m in ms if m.get('ров_зовы')]
        ров = np.mean([m['ров_окно'] / m['ров_A'] * 100 for m in р]) if р else float('nan')
        print('%-12s %6d %7.1f %9.0f %9.0f %9.0f %8.1f%% %6.1f%% %6.1f%%' %
              (эт, len(ms), np.mean([m['W'] for m in ms]), кадр.mean(), след.mean(), отс.mean(), ров,
              100 * (след / кадр).mean(), 100 * (отс / кадр).mean()))
    кадр = np.array([m['bw'] * m['bh'] for m in живые], float)
    след = np.array([m.get('след_px', 0) for m in живые], float)
    print('распределение след/кадр, %%: p10=%.1f p50=%.1f p90=%.1f · Σкадр=%.1f Mpx · Σслед=%.1f Mpx' %
          (pct(100 * след / кадр, 10), pct(100 * след / кадр, 50), pct(100 * след / кадр, 90),
           кадр.sum() / 1e6, след.sum() / 1e6))

    # 2. `_ровнять`: переплата окна относительно кадра
    р = [m for m in живые if m.get('ров_зовы')]
    if р:
        A = np.array([m['ров_A'] for m in р], float)
        O = np.array([m['ров_окно'] for m in р], float)
        T = np.array([m['ров_след'] for m in р], float)
        t = np.array([m['t_мс'] for m in р])
        print('\n== `ровнять` (текучая): %d мазков ==' % len(р))
        print('   Σкадр %.1f Mpx → Σокно %.1f Mpx (лишней работы %.0f%%) · Σслед %.1f Mpx' %
              (A.sum() / 1e6, O.sum() / 1e6, 100 * (1 - O.sum() / A.sum()), T.sum() / 1e6))
        print('   утилизация окна p10=%.1f%% p50=%.1f%% p90=%.1f%%' %
              (pct(100 * O / A, 10), pct(100 * O / A, 50), pct(100 * O / A, 90)))
        print('   ровно-мазок: %.1f мс/мазок · %.1f мкс/px кадра · %.2f мкс/px следа' %
              (t.mean(), 1e3 * (t / A).mean(), 1e3 * (t / np.maximum(T, 1)).mean()))
        print('   родная ветка (краски): %d из %d' % (sum(m.get('ров_вн', 0) for m in р), len(р)))

    # 3. время против W при похожей длине следа
    print('\n== зависит ли время мазка от W при похожем следе ==')
    ws = sorted({round(m['W']) for m in живые})
    for w0 in ws:
        ms = [m for m in живые if abs(m['W'] - w0) < 1]
        if len(ms) < 8:
            continue
        k = np.array([m['bw'] * m['bh'] for m in ms], float)
        s = np.array([m.get('след_px', 0) for m in ms], float)
        t = np.array([m['t_мс'] for m in ms])
        print('  W≈%3d: %4d мазков · кадр %7.0f · след %6.0f · след/кадр %5.1f%% · %6.1f мс · %6.3f мкс/px кадра' %
              (w0, len(ms), k.mean(), s.mean(), 100 * (s / k).mean(), t.mean(), 1e3 * (t / k).mean()))

    # 4.1 производные: сколько СНИМАЕТ окно по своему следу (прокси bbox отсчётов) и
    #     утилизация dense-Y сетки сплота (строки, реально получившие отсчёт)
    print('\n== переплата кадра (окно = bbox отсчётов ⊕ радиус стадий) ==')
    mс = [m for m in живые if m.get('бр_окно')]
    A = np.array([m['bw'] * m['bh'] for m in mс], float)
    ОТ = np.array([m['бр_окно'] for m in mс], float) / 4.0          # половина→целое: сетка вдвое мельче
    W = np.array([m['W'] for m in mс])
    r = np.maximum(2, np.round(0.2 * W)).astype(int)
    rц = np.maximum(r, np.round(0.5 * W)).astype(int)
    d = np.maximum(3 * r, 2 * rц) + 2                                # радиус, на который окно должно расти
    # прокси: квадрат по стороне sqrt(bbox отсчётов) ⊕ d (bbox — собственные отсчёты мазка)
    сторона = np.sqrt(ОТ)
    окно = np.minimum(A, (сторона + 2 * d) ** 2)
    for эт in dict.fromkeys(m['этап'] for m in mс):
        k = [i for i, m in enumerate(mс) if m['этап'] == эт]
        print('  %-12s Σкадр %7.2f Mpx → Σокно %7.2f Mpx (−%.0f%%) · медиана окно/кадр %.0f%%' %
              (эт, A[k].sum() / 1e6, окно[k].sum() / 1e6, 100 * (1 - окно[k].sum() / A[k].sum()),
               np.median(окно[k] / A[k]) * 100))
    print('  ИТОГ          Σкадр %7.2f Mpx → Σокно %7.2f Mpx (лишней работы %.0f%% по кадрам)' %
          (A.sum() / 1e6, окно.sum() / 1e6, 100 * (1 - окно.sum() / A.sum())))

    # сплот: Σ dense-Y строк (M·K) против реально занятых ячеек ≤ min(M, 9n)
    Y = np.array([4 * m['bw'] * m['bh'] * m['бр_K'] for m in mс], float)
    зан = np.array([min(min(4 * m['bw'] * m['bh'], 4 * (np.sqrt(m['бр_окно'] / 4.0) + 2) ** 2),
                        9 * m['бр_n']) * m['бр_K'] for m in mс], float)
    print('\n== `_брызги_разом` dense Y (M,K) ==')
    print('   Σстрок Y %6.1fM (×8 B = %.1f MB memset+обход за лист) → реально занятых ≤ %5.1fM (%.0f%% пустых)' %
          (Y.sum() / 1e6, 8 * Y.sum() / 1e6, зан.sum() / 1e6, 100 * (1 - зан.sum() / Y.sum())))

    # ровно-мазки: экономия на окне по своему следу (вместо union-меры выше)
    р = [m for m in живые if m.get('ров_зовы') and m.get('бр_окно')]
    if р:
        Ar = np.array([m['ров_A'] for m in р], float)
        dр = np.maximum(3 * np.maximum(2, np.round(0.2 * np.array([m['W'] for m in р]))),
                        2 * np.maximum(2, np.round(0.5 * np.array([m['W'] for m in р])))) + 2
        отр = np.array([m['бр_окно'] for m in р], float) / 4.0
        окнр = np.minimum(Ar, (np.sqrt(отр) + 2 * dр) ** 2)
        print('\n== `ровнять`: окно по СВОЕМУ следу (рядом читается лишь в близости R от своей плёнки) ==')
        print('   Σкадр %.2f Mpx → Σокно %.2f Mpx (лишней работы %.0f%%) · ровно-мазков %d' %
              (Ar.sum() / 1e6, окнр.sum() / 1e6, 100 * (1 - окнр.sum() / Ar.sum()), len(р)))
        t = np.array([m['t_мс'] for m in р])
        print('   при 100%% окне это ~%.1f с ядра `ровнять` на прогоне ⇒ снимается ~%.1f с' %
              (t.sum() / 1e3, t.sum() / 1e3 * (1 - окнр.sum() / Ar.sum())))

    # 4. стадии-агрегаты: область против полезной
    print('\n== стадии: Σобласть → Σполезно (лишняя работа) ==')
    print('%-24s %7s %10s %10s %8s' % ('место', 'зовы', 'Σобласть px', 'Σполезно px', 'лишнее'))
    for имя, r in sorted(РАМКА.items(), key=lambda kv: -(kv[1]['px'] - kv[1]['px_use'])):
        px, u = r['px'], r['px_use']
        extra = (px - u) / px * 100 if px else 0.0
        if px < 1e6 and extra < 30:
            continue
        print('%-24s %7d %10.2fM %10.2fM %7.1f%% %s' %
              (имя, r['зовы'], px / 1e6, u / 1e6, extra,
               ('доп ' + ' '.join('%s=%d' % kv2 for kv2 in r['доп'].items())) if r['доп'] else ''))

    json.dump({'рамка': {k: v for k, v in РАМКА.items()}}, open(
        путь.replace('.json', '_рамка.json'), 'w', encoding='utf-8'), ensure_ascii=False,
        default=lambda o: o.item() if hasattr(o, 'item') else float(o))
    return путь


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('режим', nargs='?', default='run', choices=('run', 'report'))
    ap.add_argument('--side', type=int, default=700)
    ap.add_argument('--seed', type=int, default=5)
    ap.add_argument('--stages', default='1234')
    a = ap.parse_args()
    global Ч
    import кисть.числа
    Ч = кисть.числа
    if a.режим == 'run':
        всего = прогон(a.side, a.seed, a.stages)
        путь = os.path.join(ЗДЕСЬ, 'out', 'algo_mazok_%d.json' % a.side)
        os.makedirs(os.path.dirname(путь), exist_ok=True)
        with open(путь, 'w', encoding='utf-8') as f:
            json.dump({'прогон_с': всего, 'мазки': МАЗКИ,
                       'рамка': {k: v for k, v in РАМКА.items()}}, f, ensure_ascii=False,
                      default=lambda o: o.item() if hasattr(o, 'item') else float(o))
        print('записано:', путь, '· мазков:', len(МАЗКИ), flush=True)
    разбор = разобрать
    разбор(a.side)


if __name__ == '__main__':
    main()
