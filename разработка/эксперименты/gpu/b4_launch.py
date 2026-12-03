# -*- coding: utf-8 -*-
"""B4 (cupy): цена launch'а и CUDA graphs на Palit 3090.
A) пустой кернел x1000 (sync в конце) — чистая цена постановки в очередь;
B) 200 мелких реальных splat-вызовов (zero+kernel) одиночными launch'ами;
C) те же 200 зовов, захваченные в CUDA graph, один replay;
D) ctypes-шов: тривиальный экспорт splat_scratch_len из kistbox.dll.
"""
import statistics, sys, time, ctypes, os, pickle
sys.path.insert(0, r"E:\Neural\aibrush-opt\разработка\out\_g1_gpu")
from g1_dev import pin_target, target_bus
pin_target()  # G1_TARGET=msi|palit
import numpy as np
import cupy as cp

props = cp.cuda.runtime.getDeviceProperties(0)
_want_cc = (12, 0) if os.environ.get("G1_TARGET") == "5090" else (8, 6)
assert (props["major"], props["minor"]) == _want_cc and props["pciBusID"] == target_bus(), props["name"]
print(f"device: {props['name'].decode()} bus {props['pciBusID']} (CVD={os.environ['CUDA_VISIBLE_DEVICES']})", flush=True)

SRC = r"""
extern "C" __global__ void noop() {}

extern "C" __global__ void fillzero(float* a, long n) {
    long i = blockIdx.x * (long)blockDim.x + threadIdx.x;
    if (i < n) a[i] = 0.f;
}

// порт _брызги_разом (укладка.py:53-126): 2x2-сведение встроено в scatter, f32-атомиксы
extern "C" __global__ void splat_f32(const double* xs, const double* ys,
                                     const float* wei, float* out,
                                     int bw, int bh, int k, long n) {
    long i = blockIdx.x * (long)blockDim.x + threadIdx.x;
    if (i >= n) return;
    int fw = 2 * bw, fh = 2 * bh;
    double xr = xs[i] * 2.0 - 0.5, yr = ys[i] * 2.0 - 0.5;
    double rx = rint(xr), ry = rint(yr);          // round-half-even = np.rint
    long ix = (long)rx, iy = (long)ry;
    if (ix < 1 || ix >= fw - 1 || iy < 1 || iy >= fh - 1) return;
    float fx = (float)(xr - rx), fy = (float)(yr - ry);
    float wx[3], wy[3];
    wx[0] = 0.5f * (0.5f - fx) * (0.5f - fx); wx[1] = 0.75f - fx * fx;
    wx[2] = 0.5f * (0.5f + fx) * (0.5f + fx);
    wy[0] = 0.5f * (0.5f - fy) * (0.5f - fy); wy[1] = 0.75f - fy * fy;
    wy[2] = 0.5f * (0.5f + fy) * (0.5f + fy);
    int hw = bw * bh;
    #pragma unroll
    for (int a = 0; a < 3; a++) {
        long jy = iy + a - 1; int oy = (int)(jy >> 1);
        for (int b = 0; b < 3; b++) {
            long jx = ix + b - 1; int ox = (int)(jx >> 1);
            float w = wy[a] * wx[b];
            int base = oy * bw + ox;
            for (int c = 0; c < k; c++) {
                float v = wei[i * k + c];
                if (v != 0.f) atomicAdd(&out[c * hw + base], w * v);
            }
        }
    }
}
"""
mod = cp.RawModule(code=SRC, options=("-use_fast_math",))
noop = mod.get_function("noop")
fillzero = mod.get_function("fillzero")
splat = mod.get_function("splat_f32")

def med(fn, reps=7, warm=2):
    for _ in range(warm):
        fn()
    ts = []
    for _ in range(reps):
        cp.cuda.Stream.null.synchronize()
        t0 = time.perf_counter()
        fn()
        cp.cuda.Stream.null.synchronize()
        ts.append((time.perf_counter() - t0) * 1e3)
    return statistics.median(ts), min(ts), max(ts)

# --- A: пустой кернел
def launches1000():
    for _ in range(1000):
        noop((1,), (32,), ())
m, lo, hi = med(launches1000)
print(f"A noop x1000: med {m:.2f} ms [{lo:.2f}..{hi:.2f}] -> {m:.3f} мкс/launch wall", flush=True)

# --- B/C: мелкие реальные splat
with open(r"E:\Neural\aibrush-opt\разработка\out\_p10_stroke_run\splat_calls_1400.pkl", "rb") as f:
    calls = pickle.load(f)
calls.sort(key=lambda d: d["bw"] * d["bh"] * d["xs"].size)
small = calls[:5]
devs = []
for d in small:
    xs = cp.asarray(d["xs"]); ys = cp.asarray(d["ys"])
    wn = np.ascontiguousarray(np.stack(d["веса"], axis=1).astype(np.float32))
    wei = cp.asarray(wn)
    k = len(d["веса"]); bw, bh = d["bw"], d["bh"]
    out = cp.zeros(k * bh * bw, dtype=cp.float32)
    n = d["xs"].size
    devs.append((xs, ys, wei, out, bw, bh, k, n))
    print(f"  мелкий вызов: n={n} bw×bh={bw}×{bh} k={k}", flush=True)
del calls

BLOCK = 256
def call_gpu(xs, ys, wei, out, bw, bh, k, n, grid_mul=1):
    nz = out.size
    fillzero(((nz + BLOCK - 1) // BLOCK,), (BLOCK,), (out, nz))
    splat(((n + BLOCK - 1) // BLOCK,), (BLOCK,), (xs, ys, wei, out, bw, bh, k, n))

def launch_seq():
    for _ in range(40):  # 5 вызовов x40 = 200 зовов
        for args in devs:
            call_gpu(*args)

m, lo, hi = med(launch_seq)
print(f"B 200 зовов (zero+splat) одиночными launch'ами: med {m:.2f} ms [{lo:.2f}..{hi:.2f}] "
      f"-> {m*1000/200:.1f} мкс/зов", flush=True)

# --- C: CUDA graph всей пачки
s = cp.cuda.Stream()
with s:
    for _ in range(3):  # warmup в не-default стриме
        launch_seq()
s.synchronize()
with s:
    cap = s.begin_capture()
    for _ in range(40):
        for args in devs:
            call_gpu(*args)
    gr = s.end_capture()

def replay():
    gr.launch()
m2, lo2, hi2 = med(replay)
print(f"C graph replay (200 зовов): med {m2:.2f} ms [{lo2:.2f}..{hi2:.2f}] -> {m2*1000/200:.1f} мкс/зов",
      flush=True)

# --- D: ctypes-шов kistbox.dll
dll = ctypes.CDLL(r"E:\Neural\aibrush-opt\разработка\kistbox\target\release\kistbox.dll")
f = dll.splat_scratch_len
f.argtypes = [ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]
f.restype = ctypes.c_size_t
N = 20000
t0 = time.perf_counter()
for _ in range(N):
    f(163, 168, 8)
dt = (time.perf_counter() - t0) / N * 1e6
print(f"D ctypes-вызов в dll (без CUDA): {dt:.3f} мкс/вызов", flush=True)
