# -*- coding: utf-8 -*-
"""R4: property-тест «пачка против скаляра» — закрытие класса NEP-50 (f32-аккумулятор).

Класс бага (R1b, пойман ассертом на полосном 2800): в фазе A `поставщик.прогнать`
траектория пошла в float32 — `py + sgn*C1[iy,ix]` по NEP-50 даёт f32 (python-float
слабый скаляр, ang — f32-поле), а золотой `paint_copy2.streamline` копит в f64
(базы из `обход` — np.float64). На y~1700 квант f32 = 1.2e-4 переводил округление
индекса поля через .5 — счёт шагов уезжал на ±1. Починено явным `float()`.

Стенд: сотни случайных мазков (не 2-3 рецепта) на БОЛЬШИХ координатах (2800, 5600 —
именно там квант f32 успевает перебить .5), на случайных полях, и покрывает все
три рецепта фазы A: массы (LT по mag), письмо (LT по coh + гейт g3), акценты
(hit-маска int()-усечением + жребий 0.30). Для каждого случая:

  1. `поставщик.прогнать` (боевой модуль) на заглушке холста -> SoA-пачки;
  2. скалярный эталон теми же жребиями: `paint_copy2.streamline` + okr + тон_скаляр
     + `кисть.путь.жест('остановка')` — тот же порядок тяг rng;
  3. ПОБитовое сравнение точек (арена pts против строк путь.жест), красок u8,
     нажима из load. Расхождение — красное.

  4. «Снят float()»: копия исходника поставщик.py с вырезанными четырьмя
     `float(...)` в фазе A грузится отдельным модулем и прогоняется на тех же
     входах — стенд КРАСЕН (ассерт «счёт k не совпал» или расхождение байтов).
     Боевой файл не правится; копия — `поставщик_снят_float.py` здесь же.

Запуск (как боевые прогоны):  cd разработка
  PYTHONPATH=..\\движок;windll_patch  python -X utf8 out\\_r4_nep50\\r4_prop.py
Артефакты: out\\_r4_nep50\\ (этот каталог). Выход 0 — зелено, 1 — красное.
"""
import argparse
import importlib.util
import io
import os
import re
import sys
import types

import numpy as np

РАЗ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # .../разработка
if РАЗ not in sys.path:
    sys.path.insert(0, РАЗ)

import paint_copy2 as эталон                                    # золотой скалярный путь
import поставщик
from кисть import путь

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))

# ------------------------------------------------------------- случайные поля
def поля_случая(side, seed):
    """ang — поэлементный f32-шум: значение поля меняется в каждой клетке, и
    флиппинг индекса на ±1 (граничный случай .5) ОБЯЗАН поменять угол (в кусочно-
    блочном поле соседняя клетка того же блока — флип молчит, детектор слепнет —
    проверено стендом). coh/mag/col — блоки 16/8 px (для них важна только
    бит-идентичность gather-индексов L/g3/нажим/цвет)."""
    r = np.random.default_rng(seed + 1)
    k = side // 16

    def блок(f, б=16):
        a = np.repeat(np.repeat(f((side // б + 1, side // б + 1)), б, 0), б, 1)
        return a[:side, :side] if a.ndim == 2 else a[:side, :side, :]

    ang = блок(lambda sh: r.uniform(-np.pi, np.pi, sh).astype(np.float32), 1)
    coh = блок(lambda sh: r.random(sh, dtype=np.float32))
    mag = блок(lambda sh: r.random(sh, dtype=np.float32))
    hit = блок(lambda sh: r.random(sh) < 0.5)
    col = блок(lambda sh: r.random(sh + (3,), dtype=np.float32), 8)
    return ang, coh, mag, hit, col


def точки_случая(r, n, side, шаг, Lmax):
    """Координаты: 60% — в краевой полосе шириной ~(Lmax+0.5)·шаг (там работает
    медленная ветка фазы A с RK2-счётом — именно её ломал f32-аккумулятор), 50% —
    с дробной частью у .5 ± 8 квантов f32 (граничный случай округления индекса
    поля)."""
    q = float(np.spacing(np.float32(side)))                 # квант f32 на этой координате
    полоса = (Lmax + 1.5) * шаг + 8.0
    xs, ys = [], []
    for _ in range(n):
        def c():
            if r.random() < 0.6:
                v = (float(r.uniform(0.0, полоса)) if r.random() < 0.5
                     else float(side - r.uniform(0.0, полоса)))
            else:
                v = float(r.uniform(2.0, side - 2.0))
            if r.random() < 0.5:
                v = float(np.floor(v) + 0.5) + float(r.uniform(-8 * q, 8 * q))
            return v
        xs.append(c())
        ys.append(c())
    return np.array(xs, np.float64), np.array(ys, np.float64)


# ------------------------------------------------------------- рецепты этапа
class Заглушка:
    """Кисть-заглушка: поставщику нужны только .ширина (в Ws) и id() для таблицы."""

    def __init__(self, ширина):
        self.ширина = float(ширина)


class Холст:
    """Заглушка холста: мазки только считаем, пиксели не кладём."""

    def __init__(self):
        self.мазки = 0

    def мазок(self, ход, цвет, br, **kw):
        self.мазки += 1


ЭТАПЫ = {
    'массы': dict(шаг=36.0, шx=44.0, шy=40.0, разброс=70.0, тон=(0.035, 0.025),
                  LT=lambda coh, mag: 4 + 3 * (1 - mag), g3=None, hit=False,
                  нажим=lambda c2: 0.6 + 0.15 * c2, ширина=40.0,
                  ровно=0.2, нагрузка=0.4, Lmax=7),
    'письмо': dict(шаг=22.0, шx=30.0, шy=26.0, разброс=40.0, тон=(0.03, 0.02),
                   LT=lambda coh, mag: 3 + 3 * coh, g3=(0.32, 0.34), hit=False,
                   нажим=lambda c2: 0.55 + 0.2 * c2, ширина=17.0,
                   ровно=None, нагрузка=0.32, Lmax=6),
    'акценты': dict(шаг=24.0, шx=26.0, шy=22.0, разброс=26.0, тон=(0.02, 0.012),
                    LT=None, g3=None, hit=True,
                    нажим=lambda c2: 0.72, ширина=8.0,
                    ровно=0.35, нагрузка=0.5, Lmax=6),
    # детектор класса: тот же код фазы A, но мелкие шаги и длинные ходы — больше
    # RK2-шагов в краевой полосе (частота f32-расхождений ~3e-4 на мазок калибрована
    # микростендом; на боевых константах она ~2e-4 — при n=800 промахи нормальны,
    # поэтому гейт стоит на этом детекторе с n=20000, а не на рецептах)
    'массы×': dict(шаг=8.0, шx=44.0, шy=40.0, разброс=70.0, тон=(0.035, 0.025),
                   LT=lambda coh, mag: 4 + 22 * (1 - mag), g3=None, hit=False,
                   нажим=lambda c2: 0.6 + 0.15 * c2, ширина=40.0,
                   ровно=0.2, нагрузка=0.4, Lmax=26),
}


def cfg_эталона(э, side, ang, coh, mag, hit, col):
    e = ЭТАПЫ[э]
    cfg = types.SimpleNamespace(
        кисти=[Заглушка(e['ширина'])], формы=[0],
        выбор=lambda c2, m2: np.zeros(len(c2), np.int64),
        нажим=e['нажим'],
        LT=None if e['LT'] is None else e['LT'](coh, mag),
        g3=e['g3'], hit=hit if e['hit'] else None,
        тон=e['тон'], шаг=e['шаг'], слой='массы', нагрузка=e['нагрузка'],
        ровно=e['ровно'], объект='x')
    return cfg, e


# ------------------------------------------------------------- пачка (поставщик)
def прогон_пачкой(модуль, э, side, seed, n):
    ang, coh, mag, hit, col = поля_случая(side, seed)
    cfg, e = cfg_эталона(э, side, ang, coh, mag, hit, col)
    r = np.random.default_rng(seed)
    bx, by = точки_случая(r, n, side, e['шаг'], e['Lmax'])
    h = Холст()
    rng = np.random.default_rng(seed + 2)
    пачки = []
    n_мазков, _ = модуль.прогнать(h, rng, None, side, side, bx, by, e['шx'], e['шy'],
                                  e['разброс'], col, ang, coh, mag, cfg, 1.0,
                                  пачки_сюда=пачки)
    строки, краски, нажимы = [], [], []
    for p in пачки:
        for i in range(len(p['n_pts'])):
            o, k = int(p['pts_off'][i]), int(p['n_pts'][i])
            строки.append(p['pts'][o:o + k])
            краски.append(p['paint'][i])
            нажимы.append(float(p['load'][i, 2]))
    return n_мазков, строки, np.array(краски, np.uint8), нажимы, (bx, by)


# ------------------------------------------------------------- скалярный эталон
def прогон_скаляром(э, side, seed, n, bx, by):
    ang, coh, mag, hit, col = поля_случая(side, seed)
    cfg, e = cfg_эталона(э, side, ang, coh, mag, hit, col)
    LT, g3 = cfg.LT, cfg.g3
    Hm1 = Wm1 = side - 1
    okr, streamline, тон = эталон.okr, эталон.streamline, эталон.тон_скаляр
    rng = np.random.default_rng(seed + 2)
    строки, краски, нажимы = [], [], []
    for X, Y in zip(bx, by):
        x = X + (rng.random() - 0.5) * e['шx'] * 0.5
        y = Y + (rng.random() - 0.5) * e['шy'] * 0.5
        xs = x + (rng.random() - 0.5) * e['разброс']
        ys = y + (rng.random() - 0.5) * e['разброс']
        if cfg.hit is not None:
            xi = int(min(max(xs, 0), Wm1))
            yi = int(min(max(ys, 0), Hm1))
            if not hit[yi, xi]:
                continue
            if rng.random() >= 0.30:
                continue
            L = int(2 + 4 * rng.random())
        else:
            iy, ix = okr(ys, Hm1), okr(xs, Wm1)
            if g3 is not None and not (coh[iy, ix] > g3[0] or mag[iy, ix] > g3[1]):
                continue
            L = int(LT[iy, ix])
        path = streamline(ang, xs, ys, e['шаг'], L, rng,
                          1.0 if rng.random() < 0.5 else -1.0)
        # тот же порядок, что в скалярном этапе: mid/тон — ДО проверки lay
        # (тон_скаляр тратит 2 тяжа даже на отброшенный путь len<2 — бюджет `+2` фазы A)
        mid = path[len(path) // 2]
        c = тон(col[okr(mid[1], Hm1), okr(mid[0], Wm1)], rng, *e['тон'])
        if len(path) < 2:                                    # lay: мазка нет, жест 0 тяг
            continue
        c2 = coh[okr(ys, Hm1), okr(xs, Wm1)]
        press = e['нажим'](c2)
        row = np.asarray(путь.жест(path.tolist(), e['ширина'], 'остановка', rng,
                                   нажим=press))
        строки.append(row)
        краски.append(c)
        нажимы.append(float(np.float64(press)))
    return len(строки), строки, np.array(краски, np.uint8), нажимы


# ------------------------------------------------------------- сверка
def тождественно(a, b):
    a, b = np.asarray(a), np.asarray(b)
    return a.shape == b.shape and a.tobytes() == b.tobytes()


def сверить(метка, пачка, эт):
    n0, с0, к0, ж0 = пачка
    n1, с1, к1, ж1 = эт
    если = []
    if n0 != n1:
        если.append('число мазков %d != %d' % (n0, n1))
    for i in range(min(n0, n1)):
        if not тождественно(с0[i], с1[i]):
            d = ~np.isclose(с0[i], с1[i], rtol=0, atol=0, equal_nan=True) \
                if с0[i].shape == с1[i].shape else None
            если.append('мазок %d: строка %s != эталон %s%s' % (
                i, с0[i].shape, с1[i].shape,
                '' if d is None else ' (различных чисел %d, напр. %r != %r)' % (
                    int(d.sum()), с0[i][np.unravel_index(d.argmax(), d.shape)],
                    с1[i][np.unravel_index(d.argmax(), d.shape)])))
            break
    if к0.shape == к1.shape and not тождественно(к0, к1):
        b = np.nonzero((к0 != к1).any(1))[0]
        если.append('краски: %d мазков, первый %d: %s != %s' % (
            len(b), b[0], к0[b[0]], к1[b[0]]))
    if len(ж0) != len(ж1) or any(x != y for x, y in zip(ж0, ж1)):
        b = [i for i in range(min(len(ж0), len(ж1))) if ж0[i] != ж1[i]]
        если.append('нажим: %d мазков (%d vs %d), первый расходящийся %s' % (
            len(b), len(ж0), len(ж1),
            '' if not b else '%d: %r != %r' % (b[0], ж0[b[0]], ж1[b[0]])))
    if если:
        print('  КРАСНО %s' % метка, flush=True)
        for с in если:
            print('    ' + с, flush=True)
        return False
    print('  зелено %s: %d мазков, точки/краски/нажим побитово = скаляр' % (метка, n0),
          flush=True)
    return True


# ------------------------------------------------------------- «снят float()»
def модуль_без_float():
    """Копия боевого поставщик.py с вырезанными `float()` в фазе A (база бага),
    загружается отдельным модулем — боевой файл не трогается."""
    исходник = os.path.join(эталон.ROOT, 'разработка', 'поставщик.py')
    код = io.open(исходник, encoding='utf-8').read()
    код2, ч = re.subn(r'float\(sgn \*', '(sgn *', код)
    if ч != 4:
        raise AssertionError('в поставщик.py найдено %d вхождений float(sgn *, ждём 4 — '
                             'стенд пора править под новый код' % ч)
    файл = os.path.join(ЗДЕСЬ, 'поставщик_снят_float.py')
    io.open(файл, 'w', encoding='utf-8').write(код2)
    spec = importlib.util.spec_from_file_location('поставщик_снят_float', файл)
    мод = importlib.util.module_from_spec(spec)
    sys.modules['поставщик_снят_float'] = мод
    spec.loader.exec_module(мод)
    return мод


# ------------------------------------------------------------- случай
def случай(модуль, э, side, seed, n, метка):
    try:
        with np.errstate(invalid='ignore', divide='ignore'):
            пачка = прогон_пачкой(модуль, э, side, seed, n)
    except AssertionError as e:
        print('  КРАСНО %s: поставщик упал: %s' % (метка, e), flush=True)
        return False
    bx, by = пачка[4]
    with np.errstate(invalid='ignore', divide='ignore'):
        эт = прогон_скаляром(э, side, seed, n, bx, by)
    return сверить(метка, пачка[:4], эт)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sides', default='2800,5600')
    ap.add_argument('--strokes', type=int, default=800)
    ap.add_argument('--detect-n', type=int, default=20000,
                    help='n мазков в детекторе (min: ожидаемое число f32-расхождений ~6)')
    ap.add_argument('--seed0', type=int, default=11)
    ap.add_argument('--no-strip', action='store_true',
                    help='не проверять, что стенд краснеет без float()')
    a = ap.parse_args()
    sides = [int(x) for x in a.sides.split(',')]
    снят = модуль_без_float()
    бо_красн = дет_промах = 0     # провал боевого / детектор не поймал снятый float()
    for side in sides:
        for э in ('массы', 'письмо', 'акценты', 'массы×'):
            n = (a.detect_n if э == 'массы×'
                 else a.strokes * (4 if э == 'акценты' else 1))   # акценты режет hit+0.30
            гейт = э == 'массы×'                  # только детектор обязан краснить снятое
            м = '%s@%d seed=%d n=%d%s' % (э, side, a.seed0, n,
                                          ' [гейт]' if гейт else ' [справка]')
            print('== %s' % м, flush=True)
            if not случай(поставщик, э, side, a.seed0, n, 'боевой    ' + м):
                бо_красн += 1
            if not a.no_strip:
                if случай(снят, э, side, a.seed0, n, 'без float() ' + м):
                    if гейт:
                        дет_промах += 1
    print('\nитог: боевых красных %d, промахов детектора %d%s'
          % (бо_красн, дет_промах, '' if not a.no_strip else '  [без проверки съёма]'),
          flush=True)
    # боевые обязаны зелёными; без --no-strip детектор каждого размера обязан покраснеть
    провал = bool(бо_красн) or (not a.no_strip and bool(дет_промах))
    sys.exit(1 if провал else 0)


if __name__ == '__main__':
    main()
