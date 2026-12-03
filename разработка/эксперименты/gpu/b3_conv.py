# -*- coding: utf-8 -*-
"""B3: dense-свёртки класса `_ровнять` (тройка коробок, separable, f32) на Palit.
Объекты: A (3,400,600) — якорь bench_par; B (48,700,525) — окно кадра @700;
C (48,1400,1050) — окно @1400. Сопоставление:
 - GPU triple-box (6 launch'ей box_pass);
 - CPU numpy f64 separable box (cumsum) live — прокси f64-ядра движка (шум P-агентов, best-of-3);
 - CPU numpy f32 (kist-f32-класс прокси) — «улучшенный CPU» нижняя оценка;
 - зафиксированные якоря: blur121 0.5 мс (400×600×3, Ф0), rovnyat_f64 2.10 с/лист 700 (tightime).
Точность: max/средн |Δ| GPU-f32 vs CPU-f64 на том же входе + масштаб относительно max поля.
"""
import statistics, sys, time, os
sys.path.insert(0, r"E:\Neural\aibrush-opt\разработка\out\_g1_gpu")
from g1_dev import pin_target, target_bus
pin_target()  # G1_TARGET=msi|palit
import numpy as np
import cupy as cp

props = cp.cuda.runtime.getDeviceProperties(0)
_want_cc = (12, 0) if os.environ.get("G1_TARGET") == "5090" else (8, 6)
assert (props["major"], props["minor"]) == _want_cc and props["pciBusID"] == target_bus()
print(f"device: {props['name'].decode()} (CVD={os.environ['CUDA_VISIBLE_DEVICES']})", flush=True)
from b4_kernels import mod
box_pass = mod.get_function("box_pass")

def cpu_box(a, r):
    """separable moving average (pad zero) по последней оси и оси -2; dtype сохраняется."""
    def mavg_axis(x, r, axis):
        x = np.moveaxis(x, axis, 0)
        c = np.cumsum(x, axis=0, dtype=np.float64)
        c = np.concatenate([np.zeros_like(c[:1]), c], 0)
        idx = np.arange(len(x))
        lo = np.clip(idx - r, 0, len(x))
        hi = np.clip(idx + r + 1, 0, len(x))
        s = (c[hi] - c[lo]) / (2 * r + 1)
        return np.moveaxis(s, 0, axis)
    y = mavg_axis(a, r, -1)
    y = mavg_axis(y, r, -2)
    return y

def cpu_triple(a, r):
    y = a
    for _ in range(3):
        y = cpu_box(y, r)
    return y

def gpu_triple(a, r, h, w, ch):
    tmp = cp.empty_like(a)
    cur, nxt = a, tmp
    for _ in range(3):
        for byCol in (0, 1):
            na, nb = (w, h) if byCol else (h, w)
            bx = (na + 31) // 32
            by = (nb + 7) // 8
            box_pass((bx, by, ch), (32, 8),
                     (cur, nxt, np.int32(h), np.int32(w), np.int32(r), np.int32(byCol)))
            cur, nxt = nxt, cur
    return cur

def med(fn, reps=5, warm=2, sync=False):
    for _ in range(warm):
        fn()
    if sync:
        cp.cuda.Stream.null.synchronize()
    ts = []
    for _ in range(reps):
        if sync:
            cp.cuda.Stream.null.synchronize()
        t0 = time.perf_counter()
        fn()
        if sync:
            cp.cuda.Stream.null.synchronize()
        ts.append(time.perf_counter() - t0)
    return statistics.median(ts), min(ts), max(ts)

def cpu_med(fn, reps=3):
    # best-of-N против шума соседей по CPU
    return med(fn, reps=reps, warm=1)[1]

R = 12
rng = np.random.default_rng(11)
for (ch, h, w, tag, anchor) in [(3, 400, 600, "A 400x600x3 (якорь blur121=0.5мс Ф0)", 0.5e-3),
                                 (48, 700, 525, "B 700x525x48 (ровнять@700)", None),
                                 (48, 1400, 1050, "C 1400x1050x48 (ровнять@1400)", None)]:
    n = ch * h * w
    # реалистичный вход: гладкое поле + шум (амплитуда как у слоёв краски 0..1)
    base = rng.random((ch, h, w)).astype(np.float64)
    sm = cpu_box(base, 24)
    src = (0.7 * sm + 0.3 * base)
    g_src = cp.asarray(src.astype(np.float32))
    # эталоны
    ref64 = cpu_triple(src, R)
    got = gpu_triple(g_src, R, h, w, ch)
    err = np.abs(got.get().astype(np.float64) - ref64)
    amax = ref64.max()
    # тайминги
    t_gpu, glo, ghi = med(lambda: gpu_triple(g_src, R, h, w, ch), sync=True)
    t64 = cpu_med(lambda: cpu_triple(src, R))                       # f64 прокси
    src32 = src.astype(np.float32)
    t32 = cpu_med(lambda: cpu_triple(src32, R))                     # f32 прокси
    print(f"{tag}: GPU triple-box {t_gpu*1000:.2f} мс [{glo*1000:.2f}..{ghi*1000:.2f}] | "
          f"CPU-f64(cumsum) {t64*1000:.1f} мс | CPU-f32 {t32*1000:.1f} мс | "
          f"GPU×CPU-f64={t64/t_gpu:.1f} GPU×CPU-f32={t32/t_gpu:.1f}", flush=True)
    print(f"   точность f32 vs f64: max|Δ|={err.max():.2e} средн|Δ|={err.mean():.2e} "
          f"max-полем={amax:.2f} max|Δ|/max={err.max()/max(amax,1e-30):.2e}", flush=True)
    del g_src, base, sm, src, src32
    cp.get_default_memory_pool().free_all_blocks()
