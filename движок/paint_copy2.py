"""Копия картины движком «Кисть», вариант 2: мазки-линии тока по полю направлений.

Отличие от варианта 1: мазки не ставятся сеткой (оттого выходил мозаичный пуантилизм), а
ведутся по линиям тока крупного поля направлений оригинала — как кисть ведут по форме.
Этапы:
  1. подмалёвок — плоская 130 px, длинные ходы (8 ширин) по горизонтали масс, сильно размытый цвет;
  2. массы — плоская 60/круглая 44 по линиям тока среднего масштаба, длина 5-7 ширин;
  3. письмо — круглая 20/растрёпанная 26 по линиям тока мелкого масштаба, только где деталь;
  4. акценты — узкая 9-14 по сильным краям и светам, 3-6 ширин.
Между этапами сушка; цвет — из оригинала с лёгким разбросом тона и тепла.
"""
import argparse
import os
import sys
import time

import numpy as np
from PIL import Image
from scipy import ndimage as nd

# Движок лежит рядом с этим файлом: `движок/paint_copy2.py` → пакет `движок/кисть`.
# Переменная AIBRUSH_ROOT перекрывает (например, для сравнения с другой версией движка).
ROOT = os.environ.get('AIBRUSH_ROOT') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(ROOT, 'движок')
sys.path.insert(0, ENGINE)
from кисть import Холст, Кисть, жест  # noqa: E402

PRESET = lambda n: os.path.join(ENGINE, 'пресеты', n + '.json')  # noqa: E731


def включить_нативные():
    """Горячие функции движка — Rust-ядрами `kistbox` (свёртки, брызги, цикл контактов мазка).

    Лист от этого НЕ меняется (сверено побитово: `verify_native.py`, гейты 700/1400 px, и все
    мазки листа проходят через ядро, `native.отчёт_цикла`), а времени на листе 1400 px это стоит
    на 40 % меньше: 138 с → 81 с. Поэтому ядра включены и здесь, и в `paint_bands` по умолчанию.
    Отключить: `--без-нативных` или `KIST_NATIVE=0` (именно env читают процессы-полосы).
    Нет собранного ядра (`kistbox/target/release/kistbox.dll`) — считаем на numpy, как раньше.
    """
    if os.environ.get('KIST_NATIVE', '1') == '0':
        return False
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        import native
        части = os.environ['KIST_NATIVE'] = os.environ.get('KIST_NATIVE', '1')
        native.поставить(только=None if части == '1'
                         else tuple(x for x in части.split(',') if x) or None)
    except Exception as e:                            # нет dll / чужая сборка — не беда, медленнее
        print('  Rust-ядра не подключены: %s: %s' % (type(e).__name__, e), flush=True)
        os.environ['KIST_NATIVE_СБОЙ'] = '%s: %s' % (type(e).__name__, e)
        if os.environ.get('KIST_NATIVE_STRICT', '0') == '1':
            raise                                     # гейты/CI: тихая потеря ×2 недопустима
        os.environ['KIST_NATIVE'] = '0'               # детям (процессам-полосам) тоже не надо
        return False
    return True


# ---------------------------------------------------------------- оригинал
def load_source(path, long_side):
    im = Image.open(path)
    a = np.asarray(im)
    if a.dtype == np.uint16:
        a = (a // 257).astype(np.uint8)
    elif a.dtype != np.uint8:
        a = np.clip(a, 0, 255).astype(np.uint8)
    im = Image.fromarray(a[..., :3]).convert('RGB')
    k = long_side / max(im.size)
    if k < 1.0:
        im = im.resize((int(round(im.size[0] * k)), int(round(im.size[1] * k))), Image.LANCZOS)
    return np.asarray(im, np.float32) / 255.0


def flow(a, sigma):
    """Поле направлений вдоль краёв (структурный тензор на масштабе sigma) + согласованность + сила."""
    L = nd.gaussian_filter(a.mean(2), sigma)
    gy, gx = np.gradient(L)
    jxx = nd.gaussian_filter(gx * gx, sigma)
    jyy = nd.gaussian_filter(gy * gy, sigma)
    jxy = nd.gaussian_filter(gx * gy, sigma)
    grad = 0.5 * np.arctan2(2 * jxy, jxx - jyy)
    coh = np.hypot(jxx - jyy, 2 * jxy) / (jxx + jyy + 1e-9)
    mag = np.clip(np.hypot(jxx, 2 * jxy, jyy) * 400, 0, 1)
    # поле сглаживаем поворото-устойчиво: усредняем векторы 2a (направление — без начала и конца)
    a2 = 2 * (grad + np.pi / 2)
    cs, sn = nd.gaussian_filter(np.cos(a2), sigma), nd.gaussian_filter(np.sin(a2), sigma)
    ang = 0.5 * np.arctan2(sn, cs)
    return ang, coh, mag


def blur_rgb(a, s):
    return np.dstack([nd.gaussian_filter(a[..., c], s) for c in range(3)])




# --- проба стоимости карт: KIST_PROBE_MAPS=<каталог>. Без переменной ниже не выполняется.
_ПРОБА_КАРТ = os.environ.get('KIST_PROBE_MAPS')
if _ПРОБА_КАРТ:
    import atexit as _atexit
    import json as _json
    import time as _time

    _карты = {"blur": 0.0, "flow": 0.0, "blur_n": 0, "flow_n": 0}
    _начало = _time.perf_counter()
    _blur0, _flow0 = blur_rgb, flow

    def blur_rgb(a, s):
        _t = _time.perf_counter()
        r = _blur0(a, s)
        _карты["blur"] += _time.perf_counter() - _t
        _карты["blur_n"] += 1
        return r

    def flow(a, sigma):
        _t = _time.perf_counter()
        r = _flow0(a, sigma)
        _карты["flow"] += _time.perf_counter() - _t
        _карты["flow_n"] += 1
        return r

    def _сброс_карт():
        try:
            os.makedirs(_ПРОБА_КАРТ, exist_ok=True)
            _карты["всего"] = _time.perf_counter() - _начало
            with open(os.path.join(_ПРОБА_КАРТ, 'maps_%d.json' % os.getpid()), 'w') as _ф:
                _json.dump(_карты, _ф)
        except OSError:
            pass

    _atexit.register(_сброс_карт)
def okr(v, max_):
    """Индекс пикселя поля по координате: те же целые, что `np.clip(np.round(v).astype(int), 0, max_)`
    (оба округляют к ближайшему чётному), но питоном: на скалярной выборке из поля это ~20 раз быстрее
    и НЕ трогает dtype поля — скаляр возвращается того же типа, что и у `m[i, j]` (поля flow — float32,
    widening в float64 сдвинул бы гейты вида `c_ > 0.32` и последние биты путей)."""
    i = round(float(v))
    return max_ if i > max_ else (0 if i < 0 else i)


def sample(m, x, y):
    return m[okr(y, m.shape[0] - 1), okr(x, m.shape[1] - 1)]


def streamline(ang, x, y, step_px, n, rng, sign=1.0):
    """Интегрирование поля направлений (RK2) — путь хода длиной n*step px от точки (x, y)."""
    H, W = ang.shape
    pts = [[x, y]]
    r = rng.random                      # тот же поток, вызывается в том же порядке
    for i in range(n):
        a0 = sample(ang, x, y)
        dx, dy = np.cos(a0) * sign, np.sin(a0) * sign
        x2, y2 = x + dx * step_px / 2, y + dy * step_px / 2
        a1 = sample(ang, x2, y2)
        dx, dy = np.cos(a1) * sign, np.sin(a1) * sign
        x, y = x + dx * step_px, y + dy * step_px
        if not (0 <= x < W and 0 <= y < H):
            break
        pts.append([x + (r() - 0.5) * step_px * 0.15, y + (r() - 0.5) * step_px * 0.15])
    return np.asarray(pts, float)


def обход(W, H, отступ, шаг_x, шаг_y, rng, перемешать=True):
    """Точки сетки хода. `перемешать` — порядок, где соседние по времени точки в разных концах
    листа (шаг, взаимно простой с числом точек: одна циклическая перестановка).

    Это про скорость: движок считает мазки processes-ами только пока их рамки не пересекаются
    («мазок, чья рамка пересекает рамку более раннего, обязан идти после него» — СПРАВОЧНИК).
    Порядком строка-за-строкой все ходы перекрываются и очередь стоит на одном ядре; вперемешку
    ходы из разных мест листа считаются разом."""
    import поставщик   # локальный импорт, как в stage_*: module-level имени нет
    # сетка в фазах общего листа (поставщик.фаза): полосы сходятся без сдвига
    # решётки; при СДВИГ=(0,0) — ровно np.arange(отступ, W, шаг), побитовость цела
    xs = поставщик.фаза(отступ, W, поставщик.СДВИГ[0], шаг_x)
    ys = поставщик.фаза(отступ, H, поставщик.СДВИГ[1], шаг_y)
    nx, ny = len(xs), len(ys)
    n = nx * ny
    if ПОРЯДОК == 'полосы':
        # вертикальные chunks: внутри полосы — строка за строкой (соседние мазки кладутся
        # в ещё сырое, как в `лист` и как в процессе-полосе `paint_bands` — оттуда гладкость),
        # полосы перемешаны round-robin по точкам: в каждый момент живые мазки в 8 разных местах
        # листа, их рамки не пересекаются — движок считает их на разных ядрах параллельно.
        c = max(1, min(ПОЛОС, nx))
        группы = [[kx + ky * nx for ky in range(ny) for kx in range(s * nx // c, (s + 1) * nx // c)]
                  for s in range(c)]
        порядок = np.array([g[t] for t in range(max(map(len, группы))) for g in группы if t < len(g)])
    elif перемешать and n > 1:
        шаг = max(1, int(n * 0.6180339887))
        from math import gcd
        while gcd(шаг, n) != 1:
            шаг += 1
        порядок = (np.arange(n) * шаг) % n
    else:
        порядок = np.arange(n)
    # Базы точек снимаем одним векторным gather-ом: bx[j], by[j] — те же np.float64, что
    # `xs[k % nx]`, `ys[k // nx]` поштучно (списки питона нельзя: тип float вместо np.float64
    # меняет промоушен в streamline — путь едет в float32). Джиттер ниже — те же операции
    # в том же порядке над теми же значениями rng (2 тяжа на точку, сначала x).
    bx = xs[порядок % nx]
    by = ys[порядок // nx]
    r = rng.random
    for j in range(n):
        yield bx[j] + (r() - 0.5) * шаг_x * 0.5, by[j] + (r() - 0.5) * шаг_y * 0.5


def tone_jitter(rgb, rng, dL=0.035, dT=0.025):
    j = (rng.random(len(rgb)) - 0.5) * 2 * dL
    w = (rng.random(len(rgb)) - 0.5) * 2 * dT
    out = rgb.copy()
    out[:, 0] = np.clip(out[:, 0] + j + w, 0, 1)
    out[:, 1] = np.clip(out[:, 1] + j, 0, 1)
    out[:, 2] = np.clip(out[:, 2] + j - w, 0, 1)
    return (out * 255 + 0.5).astype(np.uint8)


def тон_скаляр(c, rng, dL=0.035, dT=0.025):
    """tone_jitter на одном пикселе: `тон_скаляр(col[y, x], rng, ...)` побитово равен
    `tone_jitter(col[y, x][None], rng, ...)[0]` (сверено на реальном col с 20000 точек).
    Те же rng-тяги в том же порядке; та же арифметика точность-в-точность: каналы col — float32,
    сдвиги j/w — float64, канал при записи в float32-массив округляется туда же, куда в оригинале
    при присваивании в срез; `* 255 + 0.5` — в float32, `astype(uint8)` — усечение."""
    j = float(((rng.random(1) - 0.5) * 2 * dL)[0])
    w = float(((rng.random(1) - 0.5) * 2 * dT)[0])
    o = np.empty(3, np.float32)
    o[0] = min(max(float(c[0]) + j + w, 0.0), 1.0)
    o[1] = min(max(float(c[1]) + j, 0.0), 1.0)
    o[2] = min(max(float(c[2]) + j - w, 0.0), 1.0)
    return ((o * 255.0) + 0.5).astype(np.uint8)


def пл(x):
    """Шаг сетки ходов: --плотность 2 => вдвое больше мазков (время растёт пропорционально)."""
    return float(x) / ПЛОТНОСТЬ


def кш(x):
    """Ширина кисти: --кисть 0.7 => мазки мельче (детали больше, тот же счётчик мазков)."""
    return max(2.0, float(x) * КИСТЬ)


РОВНО = float(os.environ.get('KIST_ROVNO', '1'))
ПОЛОС = 8   # число вертикальных полос для `--порядок полосы` (ставит main из --полос-обхода)
# Множитель `ровно` (текучесть) через KIST_ROVNO. Это про скорость: выравнивание текучей краски
# (`_ровнять`: тройная коробочная свёртка + 48-канальное размывание пигментов) стоит ~23 % времени
# листа. 0 = пишет «как легло», борозды остаются резче — для нашей живописи чаще даже лучше.


def lay(h, brush, path, color, rng, нажим=0.65, слой='основа', нагрузка=0.4, ровно=None, объект=None,
        вид='остановка'):
    if len(path) < 2:
        return
    w = brush.ширина if hasattr(brush, 'ширина') else 40
    pts = жест(path.tolist(), w, вид, rng, нажим=нажим)
    if ровно is not None and РОВНО != 1.0:
        ровно = min(1.0, ровно * РОВНО) or None
    h.мазок(pts, color, brush, слой=слой, нагрузка=нагрузка, ровно=ровно, объект=объект)


class ПулКистей:
    """Пул копий кистей для `--пул-кистей K` — развязывает сериализацию мазков одной кистью.

    Движок выстраивает мазки одной кисти в цепочку по `id(кисть)` (кисть несёт краску:
    `кисть._остаток`, гейт `ждёт_кисть` в ядрах), поэтому число кистей на этапе — потолок
    параллелизма. С пулом каждая ячейка листа (сторона C = длинная_сторона/K) получает свою
    копию кисти: ключ — сама ячейка `(id(кисти), y//C, x//C)`, без хеша — детерминированно,
    и краска течёт внутри своей ячейки, не перепрыгивая между далёкими местами листа (и K
    копий на кисть, и больше — копии заводятся лениво, только в тех ячейках, где был мазок). При
    K=1 ячейка одна на весь лист: копия чистой кисти побитово равна оригиналу, цепь та же —
    лист совпадает с эталонным (гейт механизма).

    Копии снимаются с «матрицы» — исходной кисти, которая при включённом пуле не участвует
    ни в одном мазке и остаётся чистой (`копия()` досчитывает цепь грязной кисти — с чистой
    этого нет). Пул живёт в main до конца прогона: очередь держит кисти по id(), копии и
    матрицы держим здесь, ids не повторяются между этапами."""

    def __init__(self, k, сторона):
        self.k = k                             # ячеек на сторону (C = сторона/K, всего K×K)
        self.шаг = float(сторона) / k          # сторона ячейки C
        self._копии = {}
        self._матрицы = {}                     # исходные кисти живы: id() не переиспользуется

    def __len__(self):
        return len(self._копии)

    def взять(self, br, x, y):
        """Копия кисти `br` для ячейки, где стоит точка (x, y); при первом обращении — заводим."""
        self._матрицы.setdefault(id(br), br)
        # точку держим в листе: координата мазка может чуть выступать за край (дрифтер обхода),
        # индексы ячейки — в [0, K), иначе при K=1 «одна гигантская ячейка» разъехалась бы на две
        ключ = (id(br),
                min(max(int(y // self.шаг), 0), self.k - 1),
                min(max(int(x // self.шаг), 0), self.k - 1))
        b = self._копии.get(ключ)
        if b is None:
            b = self._копии[ключ] = br.копия()    # матрица не тронута мазками — копия чистая
        return b


# ---------------------------------------------------------------- этапы
ПЛОТНОСТЬ = 1.0   # множитель числа мазков (ставит main из --плотность)
КИСТЬ = 1.0       # множитель ширины всех кистей (--кисть)
ПОРЯДОК = 'черед'  # 'лист' — сетка строка за строкой; 'черед' — вперемешку (движок успевает
                  # считать мазки на нескольких ядрах: непересекающиеся рамки)


def stage_1(h, src, rng, W, H, pool=None):
    """Подмалёвок: широкая плоская, длинные ходы поперёк листа, цвет с большого размытия."""
    k = Кисть.из_файла(PRESET('плоская'), ширина=кш(130), разброс_тона=0.5)
    col = blur_rgb(src, 30)
    ang, _, _ = flow(src, 18.0)
    шагx = пл(120.0)                      # инварианты цикла — считаем один раз (те же числа)
    nhod = int(W / шагx) + 2
    сдвиг_у, пролёт = пл(70.0), пл(30.0)
    y = 60.0
    while y < H:
        x = -40.0 if int(y / 120) % 2 == 0 else W + 40.0
        sign = 1.0 if x < 0 else -1.0
        path = streamline(ang, x, y, шагx, nhod, rng, sign)
        if len(path) > 1:
            path[:, 1] += (rng.random(len(path)) - 0.5) * 30
            mid = path[len(path) // 2]
            if _ЦВЕТ_ПУТЬ and len(path) > 2:
                _ш = max(1, len(path) // 9)
                _pp = path[::_ш][:10]
                _ii = np.array([okr(p[1], H - 1) for p in _pp])
                _jj = np.array([okr(p[0], W - 1) for p in _pp])
                _цвет = np.median(col[_ii, _jj], axis=0)
            else:
                _цвет = col[okr(mid[1], H - 1), okr(mid[0], W - 1)]
            c = тон_скаляр(_цвет, rng, 0.02, 0.015)
            if locals().get("коль") is not None:
                _шк = max(1, len(path) // 6)
                _пк = path[::_шк][:7]
                _доля = float(np.mean([коль[okr(p[1], H - 1), okr(p[0], W - 1)] for p in _пк]))
                if _доля > _КОЛЬЦО:
                    _КОЛЬЦО_СК.append(_доля)
                    if _КОЛЬЦО_РЕЖИМ == 'цвет':
                        _цвет = окр[okr(mid[1], H - 1), okr(mid[0], W - 1)]
                        c = тон_скаляр(_цвет, rng, 0.02, 0.015)
                    else:
                        continue
            if _НЕ_ГРЯЗЬ and locals().get('фон') is not None:
                _ш = max(1, len(path) // 8)
                _pp = path[::_ш][:9]
                _ф = np.array([фон[okr(p[1], H - 1), okr(p[0], W - 1)] for p in _pp])
                if float(_ф.mean()) * 255.0 - float(np.asarray(c).mean()) > _НЕ_ГРЯЗЬ:
                    continue
            lay(h, k, path, tuple(c), rng, 0.7, 'подмалёвок', 0.5, 0.5, 'подмалёвок')
            k.вытереть()
        y += сдвиг_у + rng.random() * пролёт
    return None


def stage_2(h, src, rng, W, H, pool=None):
    """Массы: ходы по линиям тока среднего масштаба, в глади шире, в детали уже."""
    flats = [Кисть.из_файла(PRESET('плоская'), ширина=кш(w), разброс_тона=0.7) for w in (60, 50, 40, 36)]
    rnds = [Кисть.из_файла(PRESET('круглая'), ширина=кш(w), разброс_тона=0.8) for w in (44, 38, 30, 26)]
    col = blur_rgb(src, 7.0)
    ang, coh, mag = flow(src, 6.0)
    step = пл(36.0)
    разброс = пл(70.0)                    # то же число, что пл(70) в теле — вынесено из цикла
    for x, y in обход(W, H, 40.0, пл(44), пл(40), rng, ПОРЯДОК == 'черед'):
        xs = x + (rng.random() - 0.5) * разброс
        ys = y + (rng.random() - 0.5) * разброс
        c_, m_ = sample(coh, xs, ys), sample(mag, xs, ys)
        j = min(3, int(m_ * 4))
        br = flats[j] if c_ > 0.30 else rnds[j]
        if pool is not None:
            br = pool.взять(br, xs, ys)       # --пул-кистей: копия этой кисти для этой ячейки
        L = int(4 + 3 * (1 - m_))
        path = streamline(ang, xs, ys, step, L, rng, 1.0 if rng.random() < 0.5 else -1.0)
        mid = path[len(path) // 2]
        if _ЦВЕТ_ПУТЬ and len(path) > 2:
            _ш = max(1, len(path) // 9)
            _pp = path[::_ш][:10]
            _ii = np.array([okr(p[1], H - 1) for p in _pp])
            _jj = np.array([okr(p[0], W - 1) for p in _pp])
            _цвет = np.median(col[_ii, _jj], axis=0)
        else:
            _цвет = col[okr(mid[1], H - 1), okr(mid[0], W - 1)]
        c = тон_скаляр(_цвет, rng)
        if locals().get("коль") is not None:
            _шк = max(1, len(path) // 6)
            _пк = path[::_шк][:7]
            _доля = float(np.mean([коль[okr(p[1], H - 1), okr(p[0], W - 1)] for p in _пк]))
            if _доля > _КОЛЬЦО:
                _КОЛЬЦО_СК.append(_доля)
                continue
        if _НЕ_ГРЯЗЬ and locals().get('фон') is not None:
            _ш = max(1, len(path) // 8)
            _pp = path[::_ш][:9]
            _ф = np.array([фон[okr(p[1], H - 1), okr(p[0], W - 1)] for p in _pp])
            if float(_ф.mean()) * 255.0 - float(np.asarray(c).mean()) > _НЕ_ГРЯЗЬ:
                continue
        lay(h, br, path, tuple(c), rng, 0.6 + 0.15 * c_, 'массы', 0.4, 0.2, 'массы')
    return None


# «Растрёпанная» кладёт ворс пучками: `просветы` — доля ширины без волоса, `сухость` —
# Цвет мазка: радиус блюра исходника, с которого берётся цвет. Должен быть не уже
# самого мазка, иначе один тёмный пиксель красит весь штрих (на коже — «грязь»).
_БЛЮР_ЦВЕТ_3 = float(os.environ.get('KIST_БЛЮР_ЦВЕТ_3', '2.0'))
_БЛЮР_ЦВЕТ_4 = float(os.environ.get('KIST_БЛЮР_ЦВЕТ_4', '1.0'))
# Порог «тёмного выброса» в цвете мазка, уровней 0..255 (0 — выключено): KIST_ЦВЕТ_КЛЭМП.
_КЛЭМП = float(os.environ.get('KIST_ЦВЕТ_КЛЭМП', '0'))
# Цвет мазка медианой вдоль пути (1) вместо одной средней точки (0): KIST_ЦВЕТ_ПУТЬ.
_ЦВЕТ_ПУТЬ = os.environ.get('KIST_ЦВЕТ_ПУТЬ', '0') not in ('0', '', 'нет')


# Порог «тёмное на светлом»: мазок пропускается, если фон вдоль пути светлее цвета
# мазка больше чем на столько уровней (0 — выключено). KIST_НЕ_ГРЯЗЬ.
_НЕ_ГРЯЗЬ = float(os.environ.get('KIST_НЕ_ГРЯЗЬ', '0'))

# «Светлое кольцо»: мазок не ставится, если доля ярких пикселей в окне вокруг его пути
# выше порога — значит это тёмная крапина на светлой коже, а не линия по тёмному
# контуру. Признак тот же, что сработал в послойной чистке готового кадра; в цикле стоит
# только выборка из 7 точек пути, карта считается раз на этап (uniform_filter), поэтому
# прогон даже быстрее: мазков меньше. Приёмка 04.12 по метрике: крапин на светлом −30 %,
# на лице −25 %, у второго глаза −49 %, прогон −9…−13 %, SSIM к источнику −0.07.
# ПО УМОЛЧАНИЮ ВЫКЛЮЧЕНО (решение владельца 04.12, утро): на живом кадре 732 правило
# меняет кожу сильнее, чем пост-чистка готового листа, — кожа становится «гладкой» и
# теряются короткие рабочие мазки. Грязь снимает стадия --чистка (чистка_крапин.py),
# она точечная и не трогает мазки. Правило оставлено как рычаг: --кольцо 0.8 (или
# KIST_КОЛЬЦО), 0.70 чище, но съедает тонкие тёмные пряди на светлом.
# KIST_КОЛЬЦО_R — окно оценки, px; KIST_КОЛЬЦО_ЯРКИЙ — порог «яркого» пикселя (0..1);
# KIST_КОЛЬЦО_РЕЖИМ = пропуск | цвет («цвет» не пропускает мазок, а красит его в цвет
# окружения: бережёт фактуру, но грязи убирает меньше — −21 % против −30 %).
_КОЛЬЦО = float(os.environ.get('KIST_КОЛЬЦО', '0'))
_КОЛЬЦО_РЕЖИМ = os.environ.get('KIST_КОЛЬЦО_РЕЖИМ', 'пропуск')  # | 'цвет'
_КОЛЬЦО_R = int(os.environ.get('KIST_КОЛЬЦО_R', '19'))
_КОЛЬЦО_ЯРКИЙ = float(os.environ.get('KIST_КОЛЬЦО_ЯРКИЙ', '0.58'))
_КОЛЬЦО_СК = []
_КОЛЬЦО_ЛОГ = os.environ.get('KIST_КОЛЬЦО_ЛОГ')      # путь файла = писать счётчик отсечённых
if _КОЛЬЦО_ЛОГ:
    import atexit
    atexit.register(lambda: open(_КОЛЬЦО_ЛОГ, 'a').write('%d\n' % len(_КОЛЬЦО_СК)))


def _цвет_без_выбросов(col, фон):
    """Пиксели, темнее локального фона больше чем на _КЛЭМП, берут цвет фона."""
    if _КЛЭМП <= 0:
        return col
    д = фон.mean(2) - col.mean(2)
    return np.where((д > _КЛЭМП / 255.0)[..., None], фон, col)


# насколько ворс не касается холста. На мелкой кисти и плотности 4 просветы читаются как
# грязь, поэтому выводим их в среду для опытов: KIST_ПРОСВЕТЫ (0..0.9), KIST_СУХОСТЬ (0..1).
_ПРОСВЕТЫ = float(os.environ.get('KIST_ПРОСВЕТЫ', '0.35'))
_СУХОСТЬ = float(os.environ.get('KIST_СУХОСТЬ', '0.1'))
# «клочки» — насколько пряди живут врозь (щели между пучками): KIST_КЛОЧКИ (0..1),
# пусто — как в пресете. Опыт против крапин: щели показывают нижний слой.
_КЛОЧКИ = os.environ.get('KIST_КЛОЧКИ')
_ЗАМЕНА_КЛОЧКИ = {'клочки': float(_КЛОЧКИ)} if _КЛОЧКИ else {}


def stage_3(h, src, rng, W, H, pool=None):
    """Письмо по деталям: мелкие ходы по току мелкого масштаба, только где согласованность или сила велики."""
    rnds = [Кисть.из_файла(PRESET('круглая'), ширина=кш(w), разброс_тона=0.9, **_ЗАМЕНА_КЛОЧКИ) for w in (23, 20, 17, 15)]
    shag = Кисть.из_файла(PRESET('растрёпанная'), ширина=кш(26), разброс_тона=1.0, просветы=_ПРОСВЕТЫ, сухость=_СУХОСТЬ, **_ЗАМЕНА_КЛОЧКИ)
    col = blur_rgb(src, _БЛЮР_ЦВЕТ_3)
    col = _цвет_без_выбросов(col, blur_rgb(src, 6.0))
    коль = (nd.uniform_filter((src.mean(2) > _КОЛЬЦО_ЯРКИЙ).astype(np.float32),
                                size=_КОЛЬЦО_R, mode='nearest') if _КОЛЬЦО else None)
    окр = (blur_rgb(src, _КОЛЬЦО_R / 2.0)
                 if (_КОЛЬЦО and _КОЛЬЦО_РЕЖИМ == 'цвет') else None)
    фон = blur_rgb(src, 6.0) if _НЕ_ГРЯЗЬ else None
    ang, coh, mag = flow(src, 2.0)
    разброс = пл(40.0)                    # те же числа, вынесены из цикла
    шагx = пл(22.0)
    n = 0
    for x, y in обход(W, H, 26.0, пл(30), пл(26), rng, ПОРЯДОК == 'черед'):
        xs = x + (rng.random() - 0.5) * разброс
        ys = y + (rng.random() - 0.5) * разброс
        c_, m_ = sample(coh, xs, ys), sample(mag, xs, ys)
        if c_ > 0.32 or m_ > 0.34:
            br = rnds[min(3, int((1 - m_) * 4))] if c_ > 0.45 else shag
            if pool is not None:
                br = pool.взять(br, xs, ys)   # --пул-кистей: копия этой кисти для этой ячейки
            path = streamline(ang, xs, ys, шагx, int(3 + 3 * c_), rng, 1.0 if rng.random() < 0.5 else -1.0)
            mid = path[len(path) // 2]
            if _ЦВЕТ_ПУТЬ and len(path) > 2:
                _ш = max(1, len(path) // 9)
                _pp = path[::_ш][:10]
                _ii = np.array([okr(p[1], H - 1) for p in _pp])
                _jj = np.array([okr(p[0], W - 1) for p in _pp])
                _цвет = np.median(col[_ii, _jj], axis=0)
            else:
                _цвет = col[okr(mid[1], H - 1), okr(mid[0], W - 1)]
            c = тон_скаляр(_цвет, rng, 0.03, 0.02)
            if locals().get("коль") is not None:
                _шк = max(1, len(path) // 6)
                _пк = path[::_шк][:7]
                _доля = float(np.mean([коль[okr(p[1], H - 1), okr(p[0], W - 1)] for p in _пк]))
                if _доля > _КОЛЬЦО:
                    _КОЛЬЦО_СК.append(_доля)
                    if _КОЛЬЦО_РЕЖИМ == 'цвет':
                        _цвет = окр[okr(mid[1], H - 1), okr(mid[0], W - 1)]
                        c = тон_скаляр(_цвет, rng, 0.03, 0.02)
                    else:
                        continue
            if _НЕ_ГРЯЗЬ and locals().get('фон') is not None:
                _ш = max(1, len(path) // 8)
                _pp = path[::_ш][:9]
                _ф = np.array([фон[okr(p[1], H - 1), okr(p[0], W - 1)] for p in _pp])
                if float(_ф.mean()) * 255.0 - float(np.asarray(c).mean()) > _НЕ_ГРЯЗЬ:
                    continue
            lay(h, br, path, tuple(c), rng, 0.55 + 0.2 * c_, 'письмо', 0.32, None, 'письмо')
            n += 1
    return n


def stage_4(h, src, rng, W, H, pool=None):
    """Акценты: тёмные контуры и света — узкая плоская и лайнер, короткие ходы по краю."""
    narrow = Кисть.из_файла(PRESET('плоская_узкая'), ширина=кш(11), разброс_тона=0.8)
    liner = Кисть.из_файла(PRESET('лайнер'), ширина=кш(7), разброс_тона=0.6)
    col = blur_rgb(src, _БЛЮР_ЦВЕТ_4)
    col = _цвет_без_выбросов(col, blur_rgb(src, 3.0))
    коль = (nd.uniform_filter((src.mean(2) > _КОЛЬЦО_ЯРКИЙ).astype(np.float32),
                                size=_КОЛЬЦО_R, mode='nearest') if _КОЛЬЦО else None)
    окр = (blur_rgb(src, _КОЛЬЦО_R / 2.0)
                 if (_КОЛЬЦО and _КОЛЬЦО_РЕЖИМ == 'цвет') else None)
    фон = blur_rgb(src, 3.0) if _НЕ_ГРЯЗЬ else None
    ang, coh, mag = flow(src, 1.5)
    L = src.mean(2)
    dark = nd.binary_dilation((L - nd.uniform_filter(L, 25)) < -0.05, iterations=2)
    light = nd.binary_dilation((L - nd.uniform_filter(L, 41)) > 0.07, iterations=2)
    edge = nd.binary_dilation((mag > 0.30) & (coh > 0.25), iterations=1)
    разброс = пл(26.0)                    # те же числа, вынесены из цикла
    шагx = пл(24.0)
    n = 0
    for x, y in обход(W, H, 20.0, пл(26), пл(22), rng, ПОРЯДОК == 'черед'):
        xs = x + (rng.random() - 0.5) * разброс
        ys = y + (rng.random() - 0.5) * разброс
        # то же усечение, что `int(np.clip(v, 0, предел))`: min/max по месту, int() — отсечение
        xi, yi = int(min(max(xs, 0), W - 1)), int(min(max(ys, 0), H - 1))
        hit = dark[yi, xi] | light[yi, xi] | edge[yi, xi]
        if hit and rng.random() < 0.30:
            br = liner if sample(mag, xs, ys) > 0.6 else narrow
            if pool is not None:
                br = pool.взять(br, xs, ys)   # --пул-кистей: копия этой кисти для этой ячейки
            path = streamline(ang, xs, ys, шагx, int(2 + 4 * rng.random()), rng,
                              1.0 if rng.random() < 0.5 else -1.0)
            mid = path[len(path) // 2]
            if _ЦВЕТ_ПУТЬ and len(path) > 2:
                _ш = max(1, len(path) // 9)
                _pp = path[::_ш][:10]
                _ii = np.array([okr(p[1], H - 1) for p in _pp])
                _jj = np.array([okr(p[0], W - 1) for p in _pp])
                _цвет = np.median(col[_ii, _jj], axis=0)
            else:
                _цвет = col[okr(mid[1], H - 1), okr(mid[0], W - 1)]
            c = тон_скаляр(_цвет, rng, 0.02, 0.012)
            if locals().get("коль") is not None:
                _шк = max(1, len(path) // 6)
                _пк = path[::_шк][:7]
                _доля = float(np.mean([коль[okr(p[1], H - 1), okr(p[0], W - 1)] for p in _пк]))
                if _доля > _КОЛЬЦО:
                    _КОЛЬЦО_СК.append(_доля)
                    if _КОЛЬЦО_РЕЖИМ == 'цвет':
                        _цвет = окр[okr(mid[1], H - 1), okr(mid[0], W - 1)]
                        c = тон_скаляр(_цвет, rng, 0.02, 0.012)
                    else:
                        continue
            if _НЕ_ГРЯЗЬ and locals().get('фон') is not None:
                _ш = max(1, len(path) // 8)
                _pp = path[::_ш][:9]
                _ф = np.array([фон[okr(p[1], H - 1), okr(p[0], W - 1)] for p in _pp])
                if float(_ф.mean()) * 255.0 - float(np.asarray(c).mean()) > _НЕ_ГРЯЗЬ:
                    continue
            lay(h, br, path, tuple(c), rng, 0.72, 'акценты', 0.5, 0.35, 'акценты')
            n += 1
    return n


STAGES = [('подмалёвок', stage_1), ('массы', stage_2), ('письмо', stage_3), ('акценты', stage_4)]


# ---------------------------------------------------------------- R1: векторный поставщик
def stage_2в(h, src, rng, W, H, pool=None):
    """Массы — пачками (поставщик.прогнать); тот же rng-порядок, тот же лист.
    Setup побитово = stage_2 (те же кисти/поля/числа)."""
    import types
    import поставщик
    flats = [Кисть.из_файла(PRESET('плоская'), ширина=кш(w), разброс_тона=0.7) for w in (60, 50, 40, 36)]
    rnds = [Кисть.из_файла(PRESET('круглая'), ширина=кш(w), разброс_тона=0.8) for w in (44, 38, 30, 26)]
    col = blur_rgb(src, 7.0)
    ang, coh, mag = flow(src, 6.0)
    bx, by = поставщик.сетка(W, H, 40.0, пл(44), пл(40), ПОРЯДОК, ПОЛОС)
    cfg = types.SimpleNamespace(
        кисти=flats + rnds, формы=[0, 0, 0, 0, 1, 1, 1, 1],
        выбор=lambda c2, m2: np.where(c2 > 0.30, 0, 4) + np.minimum(3, (m2 * 4).astype(np.int64)),
        нажим=lambda c2: 0.6 + 0.15 * c2,
        LT=4 + 3 * (1 - mag),                      # f32-таблица L = int(4+3(1-m_))
        g3=None, hit=None,
        тон=(0.035, 0.025), шаг=пл(36.0), слой='массы', нагрузка=0.4, ровно=0.2,
        объект='массы')
    n, _ = поставщик.прогнать(h, rng, pool, W, H, bx, by, пл(44), пл(40), пл(70.0),
                              col, ang, coh, mag, cfg, РОВНО)
    return None


def stage_3в(h, src, rng, W, H, pool=None):
    """Письмо — пачками. Setup побитово = stage_3."""
    import types
    import поставщик
    rnds = [Кисть.из_файла(PRESET('круглая'), ширина=кш(w), разброс_тона=0.9, **_ЗАМЕНА_КЛОЧКИ) for w in (23, 20, 17, 15)]
    shag = Кисть.из_файла(PRESET('растрёпанная'), ширина=кш(26), разброс_тона=1.0, просветы=_ПРОСВЕТЫ, сухость=_СУХОСТЬ, **_ЗАМЕНА_КЛОЧКИ)
    col = blur_rgb(src, _БЛЮР_ЦВЕТ_3)
    col = _цвет_без_выбросов(col, blur_rgb(src, 6.0))
    коль = (nd.uniform_filter((src.mean(2) > _КОЛЬЦО_ЯРКИЙ).astype(np.float32),
                                size=_КОЛЬЦО_R, mode='nearest') if _КОЛЬЦО else None)
    окр = (blur_rgb(src, _КОЛЬЦО_R / 2.0)
                 if (_КОЛЬЦО and _КОЛЬЦО_РЕЖИМ == 'цвет') else None)
    фон = blur_rgb(src, 6.0) if _НЕ_ГРЯЗЬ else None
    ang, coh, mag = flow(src, 2.0)
    bx, by = поставщик.сетка(W, H, 26.0, пл(30), пл(26), ПОРЯДОК, ПОЛОС)
    cfg = types.SimpleNamespace(
        кисти=rnds + [shag], формы=[1, 1, 1, 1, 2],
        выбор=lambda c2, m2: np.where(c2 > 0.45, np.minimum(3, ((1 - m2) * 4).astype(np.int64)), 4),
        нажим=lambda c2: 0.55 + 0.2 * c2,
        LT=3 + 3 * coh,                            # f32-таблица L = int(3+3c_)
        g3=(0.32, 0.34), hit=None,
        тон=(0.03, 0.02), шаг=пл(22.0), слой='письмо', нагрузка=0.32, ровно=None,
        объект='письмо',
        коль=коль, окр=окр, коль_порог=_КОЛЬЦО, коль_режим=_КОЛЬЦО_РЕЖИМ)
    n, _ = поставщик.прогнать(h, rng, pool, W, H, bx, by, пл(30), пл(26), пл(40.0),
                              col, ang, coh, mag, cfg, РОВНО)
    return n


def stage_4в(h, src, rng, W, H, pool=None):
    """Акценты — пачками. Setup побитово = stage_4 (в т.ч. int() усечение координат
    hit-маски — не округление!)."""
    import types
    import поставщик
    narrow = Кисть.из_файла(PRESET('плоская_узкая'), ширина=кш(11), разброс_тона=0.8)
    liner = Кисть.из_файла(PRESET('лайнер'), ширина=кш(7), разброс_тона=0.6)
    col = blur_rgb(src, _БЛЮР_ЦВЕТ_4)
    col = _цвет_без_выбросов(col, blur_rgb(src, 3.0))
    коль = (nd.uniform_filter((src.mean(2) > _КОЛЬЦО_ЯРКИЙ).astype(np.float32),
                                size=_КОЛЬЦО_R, mode='nearest') if _КОЛЬЦО else None)
    окр = (blur_rgb(src, _КОЛЬЦО_R / 2.0)
                 if (_КОЛЬЦО and _КОЛЬЦО_РЕЖИМ == 'цвет') else None)
    фон = blur_rgb(src, 3.0) if _НЕ_ГРЯЗЬ else None
    ang, coh, mag = flow(src, 1.5)
    L = src.mean(2)
    dark = nd.binary_dilation((L - nd.uniform_filter(L, 25)) < -0.05, iterations=2)
    light = nd.binary_dilation((L - nd.uniform_filter(L, 41)) > 0.07, iterations=2)
    edge = nd.binary_dilation((mag > 0.30) & (coh > 0.25), iterations=1)
    bx, by = поставщик.сетка(W, H, 20.0, пл(26), пл(22), ПОРЯДОК, ПОЛОС)

    cfg = types.SimpleNamespace(
        кисти=[narrow, liner], формы=[0, 0],
        выбор=lambda c2, m2: np.where(m2 > 0.6, 1, 0),
                нажим=lambda c2: 0.72,
        LT=None, g3=None, hit=dark | light | edge,  # маска int()-усечения в цикле прогона
        тон=(0.02, 0.012), шаг=пл(24.0), слой='акценты', нагрузка=0.5, ровно=0.35,
        объект='акценты',
        коль=коль, окр=окр, коль_порог=_КОЛЬЦО, коль_режим=_КОЛЬЦО_РЕЖИМ)
    n, _ = поставщик.прогнать(h, rng, pool, W, H, bx, by, пл(26), пл(22), пл(26.0),
                              col, ang, coh, mag, cfg, РОВНО)
    return n


ВЕКТОР_ЭТАПЫ = [('подмалёвок', stage_1), ('массы', stage_2в),
                ('письмо', stage_3в), ('акценты', stage_4в)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--side', type=int, default=1400)
    ap.add_argument('--seed', type=int, default=11)
    ap.add_argument('--stages', default='1234')
    ap.add_argument('--поставщик', choices=('лист', 'вектор'), default='лист',
                    help='этапы 2-4: план мазков пачкой векторным поставщиком (побитово тот же лист, '
                         'снять host-потолок рождений); «лист» — прежний скалярный путь')
    ap.add_argument('--fast', action='store_true', help='без ответов мазков и подсказок: пачка кладётся быстрее')
    ap.add_argument('--cores', type=int, default=1)
    ap.add_argument('--без-нативных', action='store_false', dest='нативные',
                    help='не подменять горячие функции движка Rust-ядрами (kistbox): лист тот же, медленнее')
    ap.add_argument('--плотность', type=float, default=1.0, dest='плотность',
                    help='шаги сетки мазков делятся на это: 2 => ~4x мазков и ~4x времени')
    ap.add_argument('--кисть', type=float, default=1.0, help='множитель ширины всех кистей: 0.6 => мельче мазок')
    ap.add_argument('--кольцо', type=float, default=None, dest='кольцо',
                    help='рычаг чистоты в этапах 3-4: мазок не ставится, если окно 19 px вокруг '
                         'его пути светлее порога (по умолчанию 0 = выключено; 0.8 — приёмка по '
                         'метрике, 0.70 чище, но съедает тонкие тёмные пряди на светлом). '
                         'Переопределяет KIST_КОЛЬЦО')
    ap.add_argument('--чистка', type=float, default=0.0, dest='чистка', metavar='ПОРОГ',
                    help='стадия пост-чистки готового листа: точечно снять тёмные крапины, которые '
                         'лежат в светлом окружении (0 — выключено, 0.7 — приёмка). Работает после '
                         'сборки листа, мазки и фактуру не трогает; на 2800 px ~8 с с kistbox, '
                         '~15 с на SciPy')
    ap.add_argument('--порядок', default='черед', choices=('лист', 'черед', 'полосы'),
                    help='обход сетки: «лист» — строка за строкой, «черед» — вперемешку (нужно для ядер), '
                         '«полосы» — строка за строкой внутри вертикальных полос (--полос-обхода), полосы '
                         'перемешаны round-robin: сырое смешение внутри полосы как у process-полос, '
                         'параллелизм между полосами как у «черед»')
    ap.add_argument('--полос-обхода', type=int, default=8, dest='полос_обхода',
                    help='число вертикальных полос при --порядок полосы (по-умолчанию 8)')
    ap.add_argument('--грунт', default='214,206,193')
    ap.add_argument('--без-обзора', dest='обзор', action='store_false',
                    help='не писать обзор.png: лист от него не зависит (обзор только читает холст), '
                         'экономия ~3,5 полных кадров на лист')
    ap.add_argument('--пул-кистей', type=int, default=None, metavar='K',
                    help='этапы 2-4: вместо самой кисти в мазки идёт её копия для ячейки листа '
                         '(сторона = длинная сторона / K, копия заводится лениво при первом мазке '
                         'в ячейке; кисть-матрица остаётся чистой). Краска течёт в своей ячейке — '
                         'лист меняется; это почва для параллелизма мазков (цепочка одной кисти '
                         'развязана). По-умолчанию выключен — лист побитово эталонный')
    a = ap.parse_args()
    global ПЛОТНОСТЬ, КИСТЬ, ПОРЯДОК, ПОЛОС, _КОЛЬЦО
    if not a.нативные:
        os.environ['KIST_NATIVE'] = '0'
    if a.кольцо is not None:
        os.environ['KIST_КОЛЬЦО'] = '%g' % a.кольцо
        _КОЛЬЦО = a.кольцо
    включить_нативные()
    ПЛОТНОСТЬ, КИСТЬ = a.плотность, a.кисть
    ПОРЯДОК = {'list': 'лист', 'inter': 'черед', 'strips': 'полосы'}.get(os.environ.get('KIST_ORDER', ''), a.порядок)
    ПОЛОС = a.полос_обхода
    os.makedirs(a.out, exist_ok=True)
    t0 = time.time()
    if a.fast:
        os.environ['KIST_HINTS'] = '0'        # движок читает это при каждой подсказке

    src = load_source(a.src, a.side)
    H, W = src.shape[:2]
    print(f'оригинал {W}x{H}', flush=True)
    грунт = tuple(int(v) for v in a.грунт.split(','))
    h = Холст(W, H, грунт=грунт, px_на_мм=8.0, ядра=a.cores, замер=not a.fast,
              журнал=os.path.join(a.out, 'copy.jsonl'))
    rng = np.random.default_rng(a.seed)
    # --пул-кистей: копии кистей по ячейкам листа (этапы 2-4); живёт до конца прогона —
    # очередь держит кисти по id(), копии и матрицы должны быть живы. Этап 1 не пулизруется.
    pool = ПулКистей(a.пул_кистей, max(W, H)) if a.пул_кистей else None
    h.палитра_с(образец=src, n=14, путь=os.path.join(a.out, 'палитра.png'))
    for i, (name, fn) in enumerate(STAGES if a.поставщик == 'лист' else ВЕКТОР_ЭТАПЫ, 1):
        if str(i) not in a.stages:
            continue
        h.пометка(name, этап=i, объект=name)
        t1 = time.time()
        n = fn(h, src, rng, W, H, pool)
        h.подсушить(1.0)
        print(f'  этап {i} {name}: {n if n is not None else ""} {time.time() - t1:.0f} с'
              + (f' · пул {len(pool)} копий' if pool is not None else ''), flush=True)
    h.досчитать()
    h.png(os.path.join(a.out, 'copy.png'))
    h.png(os.path.join(a.out, 'copy_flat.png'), свет=False)
    if a.чистка:
        # крапины снимаем ВСЛЕДУ за листом: признак «тёмное в светлом» честнее
        # смотреть на готовой картине, чем запрещать мазок в момент решения
        import чистка_крапин
        б, п, с = чистка_крапин.чистить_файлы(
            os.path.join(a.out, 'copy_flat.png'), os.path.join(a.out, 'copy.png'),
            порог=a.чистка)
        print(f'  пост-чистка (порог {a.чистка:g}): крапин {б} · пикселей {п} · {с:.0f} с',
              flush=True)
    if a.обзор:
        h.обзор(цель=a.src, путь=os.path.join(a.out, 'обзор.png'))
    print(f'итого {time.time() - t0:.0f} с · мазков {h.сводка() if False else ""} → {a.out}', flush=True)


if __name__ == '__main__':
    main()
