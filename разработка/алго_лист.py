"""Замер алгоритмической лишней работы ВНЕ тела мазка (уровень листа).

Ничего не меняет в движке: обёртывает таймером интересующие функции (monkey-patch
только на время этого процесса) и прогоняет `paint_copy2` по рецепту листа. На выходе —
время/число вызовов/обработанные пиксели по каждой функции в `out/…json` + сводка в stdout.

Прогон (из `разработка`, PYTHONPATH = движок + windll_patch):

  python -X utf8 алго_лист.py --src out\\source\\__paint___…png --out out\\_алго700 --side 700 --seed 5 --fast
  python -X utf8 алго_лист.py … --prof     # второй прогон — cProfile в out/…prof
"""
import argparse
import functools
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

REC = {}          # имя -> [вызовов, секунд, пикселей, байт]


def _rec(key):
    return REC.setdefault(key, [0, 0.0, 0, 0])


def wrap(mod, name, key=None, px=None, bytes_=None):
    """Обернуть mod.name таймером. px(аргументы, ответ) -> число пикселей; bytes_ — дельта байт."""
    orig = getattr(mod, name)
    key = key or name

    @functools.wraps(orig)
    def f(*a, **k):
        t = time.perf_counter()
        try:
            r = orig(*a, **k)
            return r
        finally:
            dt = time.perf_counter() - t
            rec = _rec(key)
            rec[0] += 1
            rec[1] += dt
            try:
                if px is not None:
                    rec[2] += int(px(a, k, r))
                if bytes_ is not None:
                    rec[3] += int(bytes_(a, k, r))
            except Exception:
                pass

    setattr(mod, name, f)
    return orig


def px_slice3(a, k, r):        # (y0, y1, x0, x1)
    return (a[1] - a[0]) * (a[3] - a[2])


def px_slice4(a, k, r):        # (x0, y0, x1, y1)
    return (a[3] - a[1]) * (a[2] - a[0])


def px_h(a, k, r):             # 1-й аргумент — массив высоты/картинки
    return int(np.asarray(a[0]).size) if len(a) > 0 else 0


def px_self(self=None, *rest):
    return self.ширина * self.высота


def микро():
    """Микрозамеры без прогона листа (стенд 2800 px): композит/свет/PNG-сжатие/сшивка/палитра.
    Артефакты — во временной папке, побитовость не merяет — только время."""
    import zlib
    import tempfile
    t = lambda: time.perf_counter()
    from кисть.холст import Холст, в_16, _писать_png
    from кисть.краска import из_линейного
    from кисть.мм import в_мм
    from кисть.палитра import палитра_с

    В = Ш = 2800
    rng = np.random.default_rng(0)
    h = Холст(Ш, В, грунт=(214, 206, 193), px_на_мм=8.0, ядра=1)
    h.слой('основа')                      # один слой со «случайной краской» — тот же путь счёта, что у листа
    с = h._слои['основа']
    с.цвет[...] = rng.random((В, Ш, 3)).astype(np.float32)
    с.покрытие[...] = rng.random((В, Ш)).astype(np.float32)
    с.толщина[...] = rng.random((В, Ш)).astype(np.float32) * 0.5

    tmp = tempfile.mkdtemp()
    with в_мм(h.px_на_мм):
        x = t(); к_свет = h._картинка(True, None, (0, 0, Ш, В), 0.0, None, полосами=False); t_свет = t() - x
        x = t(); к_flat = h._картинка(False, None, (0, 0, Ш, В), 0.0, None, полосами=False); t_flat = t() - x
        u_свет = в_16(из_линейного(к_свет)); u_flat = в_16(из_линейного(к_flat))
    x = t(); _писать_png(os.path.join(tmp, 'l4.png'), В, Ш, 3, [u_свет[y:y + 128] for y in range(0, В, 128)]); t_png4 = t() - x
    x = t(); _писать_png(os.path.join(tmp, 'l1.png'), В, Ш, 3, [u_свет[y:y + 128] for y in range(0, В, 128)]); t_png1 = t() - x  # тот же уровень (движок пишется level 4 — сверка потока)

    # уровень сжатия напрямую: zlib level 4 против 1 и Pillow
    б = u_свет.astype('>u2').view(np.uint8)
    x = t(); z4 = zlib.compress(б.tobytes(), 4); tz4 = t() - x
    x = t(); z1 = zlib.compress(б.tobytes(), 1); tz1 = t() - x

    # сшивка полос (float64-накопление, как `paint_bands.сшить`) — один проход с/без света
    рубежи = [(i, min(Ш, i + 200)) for i in range(0, Ш, 200)]
    x = t()
    накопить = np.zeros((В, Ш, 3), np.float64)
    вес = np.zeros((В, Ш), np.float32)
    for (начало, конец) in рубежи:
        w = np.ones(min(Ш, конец + 160) - max(0, начало - 160), np.float32)
        a, b = max(0, начало - 160), min(Ш, конец + 160)
        накопить[:, a:b] += u_свет[:, a:b] * w[None, :, None]
        вес[:, a:b] += w[None, :]
    лист = np.clip(накопить / np.maximum(вес, 1e-6)[..., None], 0, 65535).astype(np.uint16)
    t_шить = t() - x

    # палитра_с: родное разрешение образца против холстового
    а1920 = (rng.random((1440, 1920, 3)) * 255)
    x = t(); палитра_с(а1920, 14); t_пал1920 = t() - x
    x = t(); палитра_с((rng.random((525, 700, 3)) * 255), 14); t_пал700 = t() - x

    print(json.dumps({
        'кадр 2800²': В * Ш,
        'картинка свет, с': round(t_свет, 2),
        'картинка flat, с': round(t_flat, 2),
        'PNG zlib4, с': round(t_png4, 2),
        'PNG поток повторно, с': round(t_png1, 2),
        'zlib level4 raw, с': round(tz4, 2),
        'zlib level4 размер МБ': round(len(z4) / 1e6, 1),
        'zlib level1 raw, с': round(tz1, 2),
        'zlib level1 размер МБ': round(len(z1) / 1e6, 1),
        'сшивка проход float64, с': round(t_шить, 2),
        'палитра 1920x1440, с': round(t_пал1920, 2),
        'палитра 700x525, с': round(t_пал700, 2),
    }, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src')
    ap.add_argument('--out')
    ap.add_argument('--side', type=int, default=700)
    ap.add_argument('--seed', type=int, default=5)
    ap.add_argument('--stages', default='1234')
    ap.add_argument('--fast', action='store_true')
    ap.add_argument('--prof', action='store_true', help='cProfile в out/алго_лист.prof')
    ap.add_argument('--микро', action='store_true', help='микрозамеры 2800 px без прогона листа')
    ap.add_argument('--импорт', action='store_true', help='цена import в spawn-ребёнке (для полос)')
    a = ap.parse_args()
    if a.импорт:
        import subprocess
        код = 'import paint_copy2, кисть.холст, scipy.ndimage'
        t = time.perf_counter()
        subprocess.run([sys.executable, '-X', 'utf8', '-c', код], check=True)
        print(f'spawn-ребёнок (интерпретатор + import движка): {time.perf_counter() - t:.1f} с')
        return
    if a.микро:
        микро()
        return

    import paint_copy2 as pc
    from кисть import холст as Х
    from кисть.холст import Холст
    from кисть import свет as С
    from кисть import глаз as Г
    from кисть.журнал import Журнал
    from кисть import плитки as ПЛ

    # ---- paint_copy2: обвязка листа
    wrap(pc, 'load_source', 'pc.load_source')
    wrap(pc, 'flow', 'pc.flow')
    wrap(pc, 'blur_rgb', 'pc.blur_rgb')
    wrap(pc, 'lay', 'pc.lay(весь мазок+обвязка)')
    wrap(pc, 'streamline', 'pc.streamline')
    wrap(pc, 'tone_jitter', 'pc.tone_jitter')
    for i in (1, 2, 3, 4):
        wrap(pc, f'stage_{i}', f'pc.stage_{i}')
    # `STAGES` держит прямые ссылки на функции — переставить их на обёрнутые,
    # иначе `pc.main` пойдёт их же старыми ссылками мимо таймера
    pc.STAGES = [(имя, getattr(pc, f'stage_{i}')) for i, (имя, _) in enumerate(pc.STAGES, 1)]

    # ---- scipy-проходы по кадру в этапах
    wrap(pc.nd, 'gaussian_filter', 'nd.gaussian_filter')
    wrap(pc.nd, 'uniform_filter', 'nd.uniform_filter')
    wrap(pc.nd, 'binary_dilation', 'nd.binary_dilation')

    # ---- холст: вывод/слои/свет
    wrap(Холст, 'png', 'Холст.png', px=lambda a, k, r: a[0].ширина * a[0].высота)
    wrap(Холст, 'обзор', 'Холст.обзор')
    wrap(Холст, 'палитра_с', 'Холст.палитра_с')
    wrap(Холст, 'подсушить', 'Холст.подсушить', px=lambda a, k, r: a[0].ширина * a[0].высота)
    wrap(Холст, 'пометка', 'Холст.пометка')
    wrap(Холст, 'мазок', 'Холст.мазок(итого)')
    wrap(Холст, '_мазок', 'Холст._мазок(с обвязкой журнала)')
    wrap(Холст, '_картинка', 'Холст._картинка')
    wrap(Холст, '_картинка_света', 'Холст._картинка_света(свет)',
         px=lambda a, k, r: (a[3] - a[1]) * (a[4] - a[2]))          # (self,x0,y0,x1,y1)
    wrap(Холст, '_цвет', 'Холст._цвет(композит без света)',
         px=lambda a, k, r: (a[2] - a[1]) * (a[4] - a[3]))          # (self,y0,y1,x0,x1)
    wrap(Холст, 'рельеф', 'Холст.рельеф',
         px=lambda a, k, r: (a[2] - a[1]) * ((a[4] - a[3]) if len(a) >= 5 else a[0].ширина))
    wrap(Холст, '_без_канавы', 'Холст._без_канавы',
         px=lambda a, k, r: (a[2] - a[1]) * (a[4] - a[3]))          # (self,y0,y1,x0,x1)
    wrap(Х, '_писать_png', 'холст._писать_png(zlib4)',
         px=lambda a, k, r: a[1] * a[2],
         bytes_=lambda a, k, r: os.path.getsize(a[0]) if os.path.exists(a[0]) else 0)
    wrap(ПЛ, 'поэлементно', 'плитки.поэлементно')

    # ---- свет
    wrap(С, 'множители', 'свет.множители', px=px_h)
    wrap(С, 'перелить', 'свет.перелить', px=px_h)
    wrap(С, 'вывести', 'свет.вывести', px=px_h)

    # ---- журнал
    _строка = Журнал.строка

    def строка(self, д):
        t = time.perf_counter()
        до = self._ф.tell()
        r = _строка(self, д)
        rec = _rec('Журнал.строка')
        rec[0] += 1
        rec[1] += time.perf_counter() - t
        rec[3] += self._ф.tell() - до
        return r

    Журнал.строка = строка
    wrap(Журнал, 'кисть', 'Журнал.кисть(asdict/сравнение)')

    from кисть import палитра as ПАЛ
    wrap(ПАЛ, 'палитра_с', 'палитра.палитра_с(по образцу)')

    # ---- глаза (обзор/палитра)
    wrap(Г, 'разность', 'глаз.разность')
    wrap(Г, '_загрузить', 'глаз._загрузить(PNG→float64)')
    wrap(Г, '_вид', 'глаз._вид(картинка кадра)',
         px=lambda a, k, r: (a[1][2] - a[1][0]) * (a[1][3] - a[1][1]))

    def run():
        sys.argv = ['paint_copy2.py', '--src', a.src, '--out', a.out, '--side', str(a.side),
                    '--seed', str(a.seed), '--stages', a.stages] + (['--fast'] if a.fast else [])
        pc.main()

    t0 = time.perf_counter()
    if a.prof:
        import cProfile
        import pstats
        prof = cProfile.Profile()
        prof.runctx('run()', globals(), locals())
        pth = os.path.join(a.out, 'алго_лист.prof')
        prof.dump_stats(pth)
        st = pstats.Stats(prof, stream=open(os.path.join(a.out, 'алго_лист_cprofile.txt'), 'w', encoding='utf-8'))
        st.sort_stats('tottime').print_stats(60)
    else:
        run()
    total = time.perf_counter() - t0

    os.makedirs(a.out, exist_ok=True)
    rows = sorted(REC.items(), key=lambda kv: -kv[1][1])
    lines = [f'итого прогона: {total:.1f} с']
    for имя, (n, s, px, b) in rows:
        lines.append(f'{имя:42} вызов {n:6}  {s:8.2f} с  px {px:12}  байт {b}')
    rep = '\n'.join(lines)
    print(rep)
    with open(os.path.join(a.out, 'алго_лист.json'), 'w', encoding='utf-8') as f:
        json.dump(REC, f, ensure_ascii=False, indent=1)
    with open(os.path.join(a.out, 'алго_лист.txt'), 'w', encoding='utf-8') as f:
        f.write(rep + '\n')


if __name__ == '__main__':
    main()
