# Замер фаз ОДНОГО процесса-полосы (рецепт paint_bands/paint_copy2) без spawn.
#
# Воспроизводит красить_полосу() для одной полосы листа (полоса 1 из 4, side 1400,
# seed 5+i, stages 1234, --fast, кисть 0.85, плотность 1.4, гало 160) в этом процессе
# и раскладывает время на фазы обёртками-таймерами:
#   разбор источника (gaussian/uniform/dilation в flow/blur/масках),
#   пресеты кистей (Кисть.из_файла), план (streamline/обход/tone_jitter — остаток),
#   счёт мазков (Холст.мазок, включает запись журнала), сушка (подсушить),
#   сборка кадра (_картинка/в_16),pickle результата.
# Ход: последовательно, один процесс. Вывод — таблица секунд + pickle-размеры.
import argparse
import os
import pickle
import sys
import time
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ap = argparse.ArgumentParser()
ap.add_argument('--src', required=True)
ap.add_argument('--side', type=int, default=1400)
ap.add_argument('--seed', type=int, default=5)
ap.add_argument('--stages', default='1234')
ap.add_argument('--полосы', type=int, default=4, dest='полосы')
ap.add_argument('--полоса', type=int, default=1)
ap.add_argument('--гало', type=int, default=160)
ap.add_argument('--fast', action='store_true', default=True)
ap.add_argument('--нативные', action='store_true',
                help='Rust-ядра kistbox, как по умолчанию в paint_bands (красить_полосу звать '
                     'включить_нативные); по умолчанию замер на numpy')
ap.add_argument('--плотность', type=float, default=1.4)
ap.add_argument('--кисть', type=float, default=0.85)
a = ap.parse_args()

# ---------------------------------------------------------------- таймеры
ФАЗА = defaultdict(float)
ВЫЗОВ = defaultdict(int)
STAGE = ['—']

def _обёртка(владелец, имя, ключ, цех=None):
    ориг = getattr(владелец, имя)
    def об(*ar, **kw):
        t = time.perf_counter()
        try:
            return ориг(*ar, **kw)
        finally:
            к = ключ if цех is None else f'{ключ}:{цех()}'
            ФАЗА[к] += time.perf_counter() - t
            ВЫЗОВ[к] += 1
    setattr(владелец, имя, об)
    return ориг

t_import0 = time.perf_counter()
import numpy as np
import paint_copy2 as pc
t_import = time.perf_counter() - t_import0

# ndimage-свёртки = «разбор источника». stage-контекст — по последней пометке холста.
import scipy.ndimage as nd
for ф in ('gaussian_filter', 'uniform_filter', 'binary_dilation'):
    _обёртка(nd, ф, 'разбор источника (ndimage)')
_обёртка(pc, 'blur_rgb', 'blur_rgb')
_обёртка(pc, 'flow', 'flow')
_обёртка(pc, 'streamline', 'streamline')
_обёртка(pc, 'tone_jitter', 'tone_jitter')
_обёртка(pc.Кисть, 'из_файла', 'пресеты кистей')

from кисть.холст import Холст, в_16, _писать_png
from кисть.краска import из_линейного
from кисть.мм import в_мм

# счётчик мазков по этапам — через обёртку нижнего уровня _досчитать_мазок
счетов = {'нужно': 0}
_orig_мазок = Холст.мазок
def мазок_т(self, *ar, **kw):
    t = time.perf_counter()
    try:
        return _orig_мазок(self, *ar, **kw)
    finally:
        ФАЗА[f'счёт мазков (Холст.мазок)'] += time.perf_counter() - t
        ВЫЗОВ['счёт мазков (Холст.мазок)'] += 1
        ФАЗА[f'счёт мазков:этап{STAGE[0]}'] += time.perf_counter() - t
        ВЫЗОВ[f'счёт мазков:этап{STAGE[0]}'] += 1
        счетов['нужно'] -= 1
Холст.мазок = мазок_т
_orig_подс = Холст.подсушить
_обёртка(Холст, 'подсушить', 'подсушить')
_orig_pom = Холст.пометка
def пометка_т(self, *ar, **kw):
    if kw.get('этап') is not None:
        STAGE[0] = str(kw['этап'])
    return _orig_pom(self, *ar, **kw)
Холст.пометка = пометка_т

# ---------------------------------------------------------------- лист/полоса
t0 = time.perf_counter()
src = pc.load_source(a.src, a.side)
t_load = time.perf_counter() - t0
H, W = src.shape[:2]

import paint_bands as pb
рубежи = pb.границы(a.полосы, H)
начало, конец = рубежи[a.полоса]
окно = (slice(max(0, начало - a.гало), min(H, конец + a.гало)), slice(None))
кроп = np.ascontiguousarray(src[окно])
задание = (кроп, a.seed + a.полоса, a.stages, (214, 206, 193), r'out\_замер_фазы', a.полоса,
           a.плотность, a.кисть, a.fast)
t_pj = time.perf_counter()
байты_задания = len(pickle.dumps(задание, protocol=5))
t_job_pickle = time.perf_counter() - t_pj

print(f'лист {W}x{H} · полоса {a.полоса} из {a.полосы}: кроп {кроп.shape[1]}x{кроп.shape[0]} '
      f'(лист {H} → кроп {кроп.shape[0]} px, лишняя работа ×{кроп.shape[0]/(конец-начало):.2f})')
print(f'import numpy+paint_copy2(движок): {t_import:.1f} с')
print(f'load_source: {t_load:.1f} с · pickle задания (кроп): {байты_задания/2**20:.1f} МБ за {t_job_pickle:.2f} с')

# ---------------------------------------------------------------- красить_полосу (копия с таймерами)
if a.нативные:
    print('нативные подключены:', pc.включить_нативные(), flush=True)
os.makedirs(r'out\_замер_фазы', exist_ok=True)
pc.ПЛОТНОСТЬ, pc.КИСТЬ = a.плотность, a.кисть
pc.ПОРЯДОК = 'лист'
if a.fast:
    os.environ['KIST_HINTS'] = '0'
ch, cw = кроп.shape[:2]

t0 = time.perf_counter()
h = Холст(cw, ch, грунт=(214, 206, 193), px_на_мм=8.0, ядра=1, замер=False,
          журнал=os.path.join(r'out\_замер_фазы', f'полоса_{a.полоса}.jsonl'))
t_холст = time.perf_counter() - t0
rng = np.random.default_rng(a.seed + a.полоса)

t_этапы = {}
for i, (имя, этап) in enumerate(pc.STAGES, 1):
    if str(i) not in a.stages:
        continue
    h.пометка(имя, этап=i, объект=имя)
    t1 = time.perf_counter()
    этап(h, кроп, rng, cw, ch)
    h.подсушить(1.0)
    t_этапы[f'этап {i} {имя}'] = time.perf_counter() - t1

t0 = time.perf_counter()
h.досчитать()
t_dosch = time.perf_counter() - t0

t0 = time.perf_counter()
with в_мм(h.px_на_мм):
    с_светом = в_16(из_линейного(h._картинка(True, None, (0, 0, cw, ch), 0.0, None, полосами=False)))
    плоский = в_16(из_линейного(h._картинка(False, None, (0, 0, cw, ch), 0.0, None, полосами=False)))
t_kartinka = time.perf_counter() - t0

t0 = time.perf_counter()
байт_ответа = len(pickle.dumps((a.полоса, с_светом, плоский, 0.0), protocol=5))
t_ret_pickle = time.perf_counter() - t0

t_полоса = t_холст + sum(t_этапы.values()) + t_dosch + t_kartinka + t_ret_pickle

print()
print(f'== полоса {a.полоса}: всего {t_полоса:.1f} с ==')
print(f'{"фаза":<42}{"сек":>8}  вызовов')
for к, v in sorted(ФАЗА.items(), key=lambda kv: -kv[1]):
    print(f'{к:<42}{v:>8.2f}  {ВЫЗОВ[к]}')
for к, v in t_этапы.items():
    print(f'{к:<42}{v:>8.2f}')
print(f'{"Холст(...) создание":<42}{t_холст:>8.2f}')
print(f'{"досчитать()":<42}{t_dosch:>8.2f}')
print(f'{"сборка кадра _картинка×2+в_16":<42}{t_kartinka:>8.2f}')
print(f'{"pickle ответа (2×uint16)":<42}{t_ret_pickle:>8.2f}  {байт_ответа/2**20:.1f} МБ')
print(f'мазков всего: {ВЫЗОВ["счёт мазков (Холст.мазок)"]}')
