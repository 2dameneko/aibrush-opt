# -*- coding: utf-8 -*-
"""G2/STOP-1: прямой замер «GPU-эквивалента» плотных стадий на 5090 по РЕАЛЬНЫМ размерам
из трассы 2800 (g2_трасса_агрегат.json).

Запуск (из разработки, venv GPU-ветки):
  set G1_TARGET=5090
  C:\\Users\\lekhin\\AppData\\Local\\Temp\\opencode\\g1venv\\Scripts\\python.exe -X utf8 out\\_g2_gpu\\g2_gpu_equiv.py

Для каждого класса вызовов плотной стадии мерится честный пер-колл round-trip уровня
kistgpu-варианта А: pinned H2D (f64→f32 на стафинге) → GPU-кернел (для _ровнять — triple-box
48 каналов как B3; для сплота — fillzero+splat_f32 как B2; для per-element стадий — копия-
кернел = нижняя граница трафика) → pinned D2H. Классы берутся из трассы с настоящими
частотами; хвост классов — медианный класс стадии.

Результат: Σ GPU-время прогона (серийная очередь одного владельца контекста) против Σ CPU
времени ядер -> таблица и проекция wall (модель: wall' = max(остаток CPU полос, GPU-очередь)
+ фиксmain). Печатает и пишет g2_gpu_эквивалент.txt.
"""
import json
import os
import re
import statistics
import sys
import time

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), '_g1_gpu'))

from g1_dev import pin_target, target_bus        # noqa: E402
pin_target()
import numpy as np                                # noqa: E402
import cupy as cp                                 # noqa: E402

props = cp.cuda.runtime.getDeviceProperties(0)
assert props['pciBusID'] == target_bus() == 1, 'не 5090'
print('device:', props['name'].decode(), flush=True)
sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), '_g1_gpu'))
from b4_kernels import mod, BLOCK                 # noqa: E402

box_pass = mod.get_function('box_pass')
splat = mod.get_function('splat_f32')
fillzero = mod.get_function('fillzero')

МОД2 = cp.RawModule(code=r"""
extern "C" __global__ void cpy(const float* a, float* b, long n) {
    long i = blockIdx.x * (long)blockDim.x + threadIdx.x;
    if (i < n) b[i] = a[i] * 1.0000001f;
}
""")
copy_k = МОД2.get_function('cpy')

ПИН = 22.8e9      # pinned H2D, Б/с (замер B1-5090; D2H 26.3 — берём худший в обе стороны)
ЗАПУСК = 4e-6     # мкс/launch (B4-5090)


def pinned(размер):
    pm = cp.cuda.alloc_pinned_memory(размер)
    return pm, np.frombuffer(pm, dtype=np.uint8, count=размер)  # cupy округляет буфер


def мед(ф, повт=5, warm=2):
    for _ in range(warm):
        ф()
    ц = []
    for _ in range(повт):
        т0 = time.perf_counter()
        ф()
        ц.append(time.perf_counter() - т0)
    return statistics.median(ц)


def roundtrip_rovnyat(h, w, каналы=48):
    """kistgpu-класс для _ровнять: H2D все 6 полей f32 (V,W,трогает,след = 4hw +
    цвет,ц_рядом = 6hw) → triple-box 48×h×w (B3) → D2H v2+ушло+цвет (5·h·w·4B)."""
    vin = np.ones((4, h, w), np.float32)
    cin = np.ones((6, h, w), np.float32)
    pin_v, pv = pinned(vin.nbytes)
    pin_c, pc = pinned(cin.nbytes)
    pv[:] = vin.view(np.uint8).ravel()
    pc[:] = cin.view(np.uint8).ravel()
    g = cp.ones((каналы, h, w), cp.float32)
    tmp = cp.empty_like(g)
    o1 = np.empty(h * w * 4, np.float32)      # v2+ушло+… (4 поля hw)
    o2 = np.empty(h * w * 3, np.float32)      # цвет (3 поля hw)
    po1 = cp.cuda.alloc_pinned_memory(o1.nbytes)
    po2 = cp.cuda.alloc_pinned_memory(o2.nbytes)
    h1 = np.frombuffer(po1, dtype=np.float32, count=h * w * 4)
    h2 = np.frombuffer(po2, dtype=np.float32, count=h * w * 3)
    r = 12

    def тр():
        a_v = cp.asarray(pv.view(np.float32))
        a_c = cp.asarray(pc.view(np.float32))
        cur, nxt = g, tmp
        for _ in range(3):
            for byCol in (0, 1):
                na, nb = (w, h) if byCol else (h, w)
                box_pass(((na + 31) // 32, (nb + 7) // 8, каналы), (32, 8),
                         (cur, nxt, np.int32(h), np.int32(w), np.int32(r), np.int32(byCol)))
                cur, nxt = nxt, cur
        o = cp.empty(h * w * 4, cp.float32)
        o.get(out=h1)
        o2v = cp.empty(h * w * 3, cp.float32)
        o2v.get(out=h2)
        return a_v[0] + a_c[0]
    t = мед(тр)
    del g, tmp
    cp.get_default_memory_pool().free_all_blocks()
    return t


def roundtrip_splat(n, bw, bh, k):
    xs = np.linspace(1.0, max(bw - 2, 2.0), n).astype(np.float64)
    ys = np.linspace(1.0, max(bh - 2, 2.0), n).astype(np.float64)
    wq = np.ones((n, k), np.float32)
    px = cp.cuda.alloc_pinned_memory(xs.nbytes)
    py = cp.cuda.alloc_pinned_memory(ys.nbytes)
    pw = cp.cuda.alloc_pinned_memory(wq.nbytes)
    hx = np.frombuffer(px, dtype=np.float64, count=n); hx[:] = xs
    hy = np.frombuffer(py, dtype=np.float64, count=n); hy[:] = ys
    hw = np.frombuffer(pw, dtype=np.float32, count=n * k); hw[:] = wq.ravel()
    nz = k * bh * bw
    po = cp.cuda.alloc_pinned_memory(nz * 4)
    ho = np.frombuffer(po, dtype=np.float32, count=nz)

    def тр():
        a = cp.asarray(hx); b = cp.asarray(hy); w_ = cp.asarray(hw)
        o = cp.empty(nz, cp.float32)
        fillzero(((nz + BLOCK - 1) // BLOCK,), (BLOCK,), (o, np.int64(nz)))
        splat(((n + BLOCK - 1) // BLOCK,), (BLOCK,),
              (a, b, w_, o, np.int32(bw), np.int32(bh), np.int32(k), np.int64(n)))
        o.get(out=ho)
        return ho[0]
    t = мед(тр)
    return t


def roundtrip_copy(в_байт, из_байт):
    """per-element стадия: H2D f32 (в_байт/2) → copy-кернел (трафик из_байт f32) → D2H (из/2)."""
    n_в = max(16, int(в_байт / 2 / 4))
    n_из = max(16, int(из_байт / 4))
    src_np = np.ones(n_в, np.float32)
    p = cp.cuda.alloc_pinned_memory(src_np.nbytes)
    hp = np.frombuffer(p, dtype=np.float32, count=n_в); hp[:] = src_np
    a = cp.ones(n_из, cp.float32)
    b = cp.empty(n_из, cp.float32)
    out_np = np.empty(n_из, np.float32)
    po = cp.cuda.alloc_pinned_memory(out_np.nbytes)
    ho = np.frombuffer(po, dtype=np.float32, count=n_из)

    def тр():
        g = cp.asarray(hp)
        copy_k(((n_из + 255) // 256,), (256,), (g, b, np.int64(min(n_в, n_из))))
        if n_из > n_в:
            copy_k(((n_из - n_в + 255) // 256,), (256,), (b, b, np.int64(n_из - n_в)))
        b.get(out=ho)
        return g[0]
    t = мед(тр)
    del a, b
    cp.get_default_memory_pool().free_all_blocks()
    return t


ДАТИПЫ = ('f8', 'f4', 'f2', 'i8', 'i4', 'i2', 'i1',
          'u8', 'u4', 'u2', 'u1', 'b1', 'c16', 'c8')


def разбор_сигнатуры(сиг):
    """Токен трассировщика = dtype.str + 'x'-сцепленная форма + 'C'/'?'.
    -> (список (датип, форма), инты из '#a,b|' префикса)."""
    инты = []
    ч = сиг
    if ч.startswith('#'):
        ints_s, _, ч = ч.partition('|')
        инты = [int(х) for х in ints_s[1:].split(',') if х.lstrip('-').isdigit()]
    массивы = []
    for токен in ч.split('|'):
        т = токен.lstrip('<>=|').rstrip('C?')
        датип = None
        for ди in ДАТИПЫ:
            if т.startswith(ди) and (len(т) == len(ди) or not т[len(ди)].isalpha()):
                датип = ди
                break
        if датип is None:
            continue
        ост = т[len(датип):]
        форма = tuple(int(х) for х in ост.split('x') if х.isdigit()) if ост else ()
        if форма:
            массивы.append((датип, форма))
    return массивы, инты


def main():
    агр = json.load(open(os.path.join(ЗДЕСЬ, 'g2_трасса_агрегат.json'), encoding='utf-8'))
    разм = агр['размер']
    стр = []
    стр.append('== GPU-эквивалент на 5090 по трассе %s (процессов %d, Σ полос %.0f с) ==' %
               (агр['каталог'], агр['процессов'], sum(агр['полосы_сек'])))

    итоги = {}          # стадия -> dict(cpu_сек, gpu_сек, зовы)

    def классы(имя_стадии, топ=8):
        с = разм.get(имя_стадии, {})
        отсорт = sorted(с.items(), key=lambda kv: -kv[1][1])   # по суммарному времени
        Σзов = sum(v[0] for v in с.values())
        return отсорт[:топ], Σзов

    # ---------- _ровнять: triple-box 48 каналов + пересылки
    Σgpu = Σcpu = 0.0
    кассы, Σз = классы('_ровнять')
    measured = {}
    for сиг, (н, т, б) in кассы:
        м, _ = разбор_сигнатуры(сиг)
        if not м:
            continue
        h, w = м[0][1][0], м[0][1][1]
        if (h, w) not in measured:
            measured[(h, w)] = roundtrip_rovnyat(h, w)
        t = measured[(h, w)]
        Σgpu += t * н
        Σcpu += т
        стр.append('  _ровнять %dx%d: %5d зовов × %.2f мс = %6.2f с GPU (CPU ядро-класс: %.2f с)'
                   % (w, h, н, t * 1e3, t * н, т))
    leftovers = Σз - sum(v[0] for _, v in кассы)
    if leftovers > 0 and measured:
        tм = statistics.median(list(measured.values()))
        Σgpu += tм * leftovers
        стр.append('  _ровнять хвост: %d зовов × медиана %.2f мс = %.2f с GPU'
                   % (leftovers, tм * 1e3, tм * leftovers))
    Rov = агр['ядро'].get('rovnyat_f64', [0, 0])[1]
    итоги['_ровнять'] = dict(cpu=Rov, gpu=Σgpu)
    стр.append(' ИТОГ _ровнять: CPU %.1f с → GPU %.1f с (×%.1f)'
               % (Rov, Σgpu, Rov / max(Σgpu, 1e-9)))

    # ---------- сплот: splat9 round-trip
    Σgpu = Σcpu = 0.0
    кассы, Σз = классы('_брызги_разом')
    measured = {}
    for сиг, (н, т, б) in кассы:
        м, инты = разбор_сигнатуры(сиг)
        if not м or len(инты) < 2:
            continue
        n = м[0][1][0]
        bw, bh = инты[0], инты[1]
        к_байт = б / н - 16 * n
        k = max(2, int(round(к_байт / (8 * n)))) if n else 2
        k = min(k, 16)
        ключ = (n, bw, bh, k)
        if ключ not in measured:
            measured[ключ] = roundtrip_splat(n, bw, bh, k)
        t = measured[ключ]
        Σgpu += t * н
        Σcpu += т
        if н > 300:
            стр.append('  сплот n=%d %dx%d k=%d: %5d зовов × %.3f мс = %6.2f с GPU (CPU %.2f с)'
                       % (n, bw, bh, k, н, t * 1e3, t * н, т))
    leftovers = Σз - sum(v[0] for _, v in кассы)
    if leftovers > 0 and measured:
        tм = statistics.median(list(measured.values()))
        Σgpu += tм * leftovers
    spl = агр['ядро'].get('splat9_f64', [0, 0])[1]
    итоги['сплот'] = dict(cpu=spl, gpu=Σgpu)
    стр.append(' ИТОГ сплот: CPU %.1f с → GPU %.1f с (×%.1f)'
               % (spl, Σgpu, spl / max(Σgpu, 1e-9)))

    # ---------- per-element стадии: копия-кернел нижняя граница
    # (только те, чьи ядра ≥100 мкс/зов — мелкие на GPU проигрывают латентности)
    для_копии = ['_разровнять', '_вмешать', '_тон_борозды', '_сплошь', '_зона_кома',
                 '_осел', '_валик_бока', '_в_плёнку']
    for имя in для_копии:
        кассы, Σз = классы(имя, топ=4)
        Σgpu = 0.0
        for сиг, (н, т, б) in кассы:
            t = roundtrip_copy(б / н, б / н)          # входы≈выходы по объёму
            Σgpu += t * н
        leftovers = Σз - sum(v[0] for _, v in кассы)
        if leftovers > 0 and кассы:
            бм = statistics.median([б / н for _, (н, т, б) in кассы])
            Σgpu += roundtrip_copy(бм, бм) * leftovers
        ст_cpu = агр['стадия'].get(имя, [0, 0])[1]
        # из CPU-времени стадии вычитаем уже учтённое ядро (оно в GPU-части)
        итоги[имя] = dict(cpu=ст_cpu, gpu=Σgpu)
        стр.append('  %-14s: CPU стадия %6.2f с → GPU-эквивалент %6.2f с' % (имя, ст_cpu, Σgpu))

    Σ_cpu_пл = sum(v['cpu'] for v in итоги.values())
    Σ_gpu = sum(v['gpu'] for v in итоги.values())
    стр.append('')
    стр.append('Σ переносимых плотных стадий: CPU busy %.1f с → GPU-очередь %.1f с' %
               (Σ_cpu_пл, Σ_gpu))
    текст = '\n'.join(стр)
    with open(os.path.join(ЗДЕСЬ, 'g2_gpu_эквивалент.txt'), 'w', encoding='utf-8') as f:
        f.write(текст + '\n')
    json.dump({k: v for k, v in итоги.items()}, open(
        os.path.join(ЗДЕСЬ, 'g2_gpu_эквивалент.json'), 'w', encoding='utf-8'),
        ensure_ascii=False, indent=1)
    print(текст)


if __name__ == '__main__':
    main()
