# -*- coding: utf-8 -*-
"""B2: splat9 на 120 реальных вызовах (П10 splat_calls_1400.pkl).
Сравнение: CPU kistbox splat9_f64 (нативная dll, тот же код, что в листе) vs
GPU f32 (cupy RawKernel, атомиксы, 2x2-сведение встроено) в трёх режимах:
  M1 resident: всё на device, пакет без sync'ов, sync в конце (потолок);
  M2 + final D2H: пакет + скачивание всех 120 полей в конце;
  M3 round-trip: на каждый зов H2D входов + ядро + D2H поля + sync (dense-хвост на CPU).
Плюс точность f32 против baseline-байтов splat9_f64 из pkl.
"""
import statistics, sys, time, ctypes, os, pickle
sys.path.insert(0, r"E:\Neural\aibrush-opt\разработка\out\_g1_gpu")
from g1_dev import pin_target, target_bus
pin_target()  # G1_TARGET=msi|palit
import numpy as np
import cupy as cp

props = cp.cuda.runtime.getDeviceProperties(0)
_want_cc = (12, 0) if os.environ.get("G1_TARGET") == "5090" else (8, 6)
assert (props["major"], props["minor"]) == _want_cc and props["pciBusID"] == target_bus()
print(f"device: {props['name'].decode()} (CVD={os.environ['CUDA_VISIBLE_DEVICES']})", flush=True)

from b4_kernels import mod, BLOCK  # общий модуль с исходниками кернелов (b4_kernels.py)
splat = mod.get_function("splat_f32")
fillzero = mod.get_function("fillzero")

print("читаю splat_calls_1400.pkl ...", flush=True)
t0 = time.perf_counter()
with open(r"E:\Neural\aibrush-opt\разработка\out\_p10_stroke_run\splat_calls_1400.pkl", "rb") as f:
    calls = pickle.load(f)
print(f"пакет: {len(calls)} вызовов, загрузка {time.perf_counter()-t0:.1f} с", flush=True)

# --- CPU baseline: нативная dll (тот же splat9_f64, что в движке)
dll = ctypes.CDLL(r"E:\Neural\aibrush-opt\разработка\kistbox\target\release\kistbox.dll")
sp = dll.splat9_f64
sp.argtypes = [ctypes.c_void_p] * 2 + [ctypes.c_size_t] * 3 + \
              [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
sp.restype = ctypes.c_size_t
u = lambda a: a.ctypes.data_as(ctypes.c_void_p)

pre = []
for d in calls:
    xs = np.ascontiguousarray(d["xs"]); ys = np.ascontiguousarray(d["ys"])
    wn = np.ascontiguousarray(np.stack(d["веса"], axis=1))  # (n,k) f64
    k = len(d["веса"]); bw, bh = d["bw"], d["bh"]
    pre.append((xs, ys, wn, k, bw, bh, d["ответ"]))
n_tot = sum(p[0].size for p in pre)
k_tot = sum(p[3] for p in pre)
print(f"Σn={n_tot}, k p50={int(np.median([p[3] for p in pre]))}", flush=True)

sc_max = int(dll.splat_scratch_len(max(p[4] for p in pre), max(p[5] for p in pre), 8))
sc_buf = np.zeros(sc_max, np.float64)          # как кэшированный _буфер движка

def cpu_pkg():
    outs = []
    for xs, ys, wn, k, bw, bh, _ in pre:
        out = np.empty((k, bh, bw), np.float64)
        sp(u(xs), u(ys), xs.size, bw, bh, u(wn), k, u(out), u(sc_buf))
        outs.append(out)
    return outs

cpu_ts = []
for rep in range(5):
    t0 = time.perf_counter()
    outs_cpu = cpu_pkg()
    cpu_ts.append(time.perf_counter() - t0)
print(f"CPU splat9_f64 пакет (120 зовов, 5 повторов): med {statistics.median(cpu_ts)*1000:.0f} мс "
      f"min {min(cpu_ts)*1000:.0f} max {max(cpu_ts)*1000:.0f}  "
      f"(для масштаба: П10 зафиксировал 749 мс на 250 зовов / 426 мс окно)", flush=True)

# --- GPU
g_in = []
t0 = time.perf_counter()
for xs, ys, wn, k, bw, bh, base in pre:
    gxs = cp.asarray(xs); gys = cp.asarray(ys)
    gwn = cp.asarray(wn.astype(np.float32))
    gout = cp.zeros(k * bh * bw, dtype=cp.float32)
    g_in.append((gxs, gys, gwn, gout, bw, bh, k, xs.size, base))
cp.cuda.Stream.null.synchronize()
print(f"H2D всего пакета (f64 координаты + f32 веса): {time.perf_counter()-t0:.2f} с", flush=True)

def gpu_pkg():
    for gxs, gys, gwn, gout, bw, bh, k, n, _ in g_in:
        nz = gout.size
        fillzero(((nz + BLOCK - 1) // BLOCK,), (BLOCK,), (gout, nz))
        splat(((n + BLOCK - 1) // BLOCK,), (BLOCK,), (gxs, gys, gwn, gout, bw, bh, k, n))

def med(fn, reps=5, warm=1):
    for _ in range(warm):
        fn()
    ts = []
    for _ in range(reps):
        cp.cuda.Stream.null.synchronize()
        t0 = time.perf_counter()
        fn()
        cp.cuda.Stream.null.synchronize()
        ts.append(time.perf_counter() - t0)
    return statistics.median(ts), min(ts), max(ts)

m, lo, hi = med(gpu_pkg)
print(f"M1 GPU resident пакет (120 зовов, без sync'ов): med {m*1000:.1f} мс "
      f"[{lo*1000:.1f}..{hi*1000:.1f}] -> ×{statistics.median(cpu_ts)/m:.1f} к CPU", flush=True)

host_flat = np.empty(sum(g[3].size for g in g_in), dtype=np.float32)
def gpu_pkg_dl():
    gpu_pkg()
    off = 0
    for gxs, gys, gwn, gout, bw, bh, k, n, _ in g_in:
        sz = gout.size
        host_flat[off:off + sz] = gout.get()
        off += sz
    return host_flat
m2, lo2, hi2 = med(gpu_pkg_dl)
tot_bytes = sum(g[3].size for g in g_in) * 4
print(f"M2 GPU + финальное скачивание полей ({tot_bytes/2**20:.0f} МБ): med {m2*1000:.1f} мс "
      f"[{lo2*1000:.1f}..{hi2*1000:.1f}]", flush=True)

def gpu_roundtrip():
    for (xs, ys, wn, k, bw, bh, _), (gxs, gys, gwn, gout, *_r) in zip(pre, g_in):
        n = xs.size
        xs_h = xs; ys_h = ys; wn_h = gwn.get()  # host-источники (f64+свежий f32 хост-копия)
        a = cp.asarray(xs_h); b = cp.asarray(ys_h); w = cp.asarray(wn_h)
        o = cp.empty(gout.size, dtype=cp.float32)
        nz = o.size
        fillzero(((nz + BLOCK - 1) // BLOCK,), (BLOCK,), (o, nz))
        splat(((n + BLOCK - 1) // BLOCK,), (BLOCK,), (a, b, w, o, bw, bh, k, n))
        _ = o.get()
m3, lo3, hi3 = med(gpu_roundtrip, reps=3)
print(f"M3 GPU round-trip per call (H2D+zero+splat+D2H): med {m3*1000:.1f} мс "
      f"[{lo3*1000:.1f}..{hi3*1000:.1f}] -> ×{statistics.median(cpu_ts)/m3:.2f} к CPU", flush=True)

# --- точность f32 против baseline f64 (эталонные байты splat9_f64 в pkl)
worst_abs = 0.0; worst_rel = 0.0; by_field = 0.0
n_tie = 0
for gxs, gys, gwn, gout, bw, bh, k, n, base in g_in:
    res = cp.asnumpy(gout).reshape(k, bh, bw)
    for c in range(k):
        b = base[c]
        e = np.abs(res[c] - b)
        amax = b.max() if b.max() > 0 else 1.0
        worst_abs = max(worst_abs, e.max())
        worst_rel = max(worst_rel, e.max() / amax)
        by_field += e.mean() * b.size
    # счётники ties (xr ровно .5 — ловушка round-to-even)
    xr = np.asarray(gxs.get()) * 2.0 - 0.5
    n_tie += int(np.sum(np.abs(xr % 1.0 - 0.5) < 1e-12))
print(f"точность f32 vs baseline f64: max |Δ| = {worst_abs:.3e}, "
      f"max |Δ|/max поля = {worst_rel:.3e}, средн |Δ| = {by_field/sum(g[3].size for g in g_in):.3e}; "
      f"ровных ties x.5 в данных: {n_tie}", flush=True)
