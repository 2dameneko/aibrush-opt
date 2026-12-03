# -*- coding: utf-8 -*-
"""M3-ретест (5090): round-trip per call в двух вариантах sync — на каждое поле vs один sync в конце.
Гипотеза: на WDDM каждый .get() — это full-context sync с большой задержкой."""
import statistics, sys, time, os, pickle
sys.path.insert(0, r"E:\Neural\aibrush-opt\разработка\out\_g1_gpu")
from g1_dev import pin_target, target_bus
pin_target()
import numpy as np
import cupy as cp

props = cp.cuda.runtime.getDeviceProperties(0)
assert props["pciBusID"] == target_bus()
print("device:", props["name"].decode(), "| stream prioritize:", cp.cuda.Stream)
from b4_kernels import mod, BLOCK
splat = mod.get_function("splat_f32")
fillzero = mod.get_function("fillzero")

with open(r"E:\Neural\aibrush-opt\разработка\out\_p10_stroke_run\splat_calls_1400.pkl", "rb") as f:
    calls = pickle.load(f)
if os.environ.get("G1_ALL"):
    pass           # полный пакет 120
else:
    calls = calls[:40]

def build():
    g = []
    for d in calls:
        xs = np.ascontiguousarray(d["xs"]); ys = np.ascontiguousarray(d["ys"])
        wn = np.ascontiguousarray(np.stack(d["веса"], axis=1).astype(np.float32))
        k = len(d["веса"]); bw, bh = d["bw"], d["bh"]
        g.append((xs, ys, wn, k, bw, bh))
    return g
pre = build()

def roundtrip(sync_each):
    tot = 0
    for xs, ys, wn, k, bw, bh in pre:
        n = xs.size
        a = cp.asarray(xs); b = cp.asarray(ys); w = cp.asarray(wn)
        o = cp.empty(k * bh * bw, dtype=cp.float32)
        nz = o.size
        fillzero(((nz + BLOCK - 1) // BLOCK,), (BLOCK,), (o, nz))
        splat(((n + BLOCK - 1) // BLOCK,), (BLOCK,), (a, b, w, o, bw, bh, k, n))
        h = o.get()
        if sync_each:
            cp.cuda.Stream.null.synchronize()
        tot += h[0]
    if not sync_each:
        cp.cuda.Stream.null.synchronize()
    return tot

def med(fn, reps=5, warm=1):
    for _ in range(warm):
        fn()
    ts = []
    for _ in range(reps):
        t0 = time.perf_counter(); fn(); ts.append((time.perf_counter() - t0) * 1e3)
    return statistics.median(ts), min(ts), max(ts)

m, lo, hi = med(lambda: roundtrip(True))
print(f"M3 sync-on-each-get x{len(pre)}: med {m:.1f} ms [{lo:.1f}..{hi:.1f}] -> {m/len(pre)*1000:.0f} мкс/зов")
m, lo, hi = med(lambda: roundtrip(False))
print(f"M3 async-gets (один sync в конце) x{len(pre)}: med {m:.1f} ms [{lo:.1f}..{hi:.1f}] -> {m/len(pre)*1000:.0f} мкс/зов")

# чистый H2D+D2H per call без ядра (оценка пересылочного дна)
def transfer_only():
    tot = 0
    for xs, ys, wn, k, bw, bh in pre:
        a = cp.asarray(xs); b = cp.asarray(ys); w = cp.asarray(wn)
        h = a.get(); tot += h[0]
    cp.cuda.Stream.null.synchronize()
    return tot
m, lo, hi = med(transfer_only)
print(f"пересылка H2D+D2H без ядра x{len(pre)}: med {m:.1f} ms -> {m/len(pre)*1000:.0f} мкс/зов")

# --- честный per-call round-trip на PINNED стафинге (как сделает kistgpu: C++ лер) ---
pins = []
for xs, ys, wn, k, bw, bh in pre:
    def pin_of(arr):
        pm = cp.cuda.alloc_pinned_memory(arr.nbytes)
        h = np.frombuffer(pm, dtype=arr.dtype, count=arr.size).reshape(arr.shape)
        h[:] = arr
        return pm, h
    px, hx = pin_of(xs); py, hy = pin_of(ys); pw, hw = pin_of(wn)
    po = cp.cuda.alloc_pinned_memory(k * bh * bw * 4)
    pins.append((px, hx, py, hy, pw, hw, po, k, bw, bh))

def roundtrip_pinned2():
    tot = 0
    for px, hx, py, hy, pw, hw, po, k, bw, bh in pins:
        n = hx.size
        a = cp.asarray(hx); b = cp.asarray(hy); w = cp.asarray(hw)
        o = cp.empty(k * bh * bw, dtype=cp.float32)
        nz = o.size
        fillzero(((nz + BLOCK - 1) // BLOCK,), (BLOCK,), (o, nz))
        splat(((n + BLOCK - 1) // BLOCK,), (BLOCK,), (a, b, w, o, bw, bh, k, n))
        dst = np.frombuffer(po, dtype=np.float32, count=nz)
        o.get(out=dst)          # D2H в pinned-приёмник, синхронно
        tot += dst[0]
    return tot

try:
    m, lo, hi = med(roundtrip_pinned2)
    print(f"M3 pinned H2D/D2H x{len(pre)} (H2D pinned + ядро + D2H в pinned, sync на каждом get): "
          f"med {m:.1f} ms [{lo:.1f}..{hi:.1f}] -> {m/len(pre)*1000:.0f} мкс/зов")
except Exception as e:
    print("pinned-тест не завёлся:", type(e).__name__, e)

