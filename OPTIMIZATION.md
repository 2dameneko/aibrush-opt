# Optimization notes (aibrush-opt)

English summary of what this fork changes and how to verify it. The working journals
of this effort are kept locally; this file is the public digest.

## The rule

Every change to the engine or the pipeline is accepted only when:

1. the painted sheet is **bit-exact** — same md5 as the reference render, and
2. it actually wins on wall-clock time in an A/B run of HEAD vs the working tree
   (`разработка/ab_tail.py` rebuilds the Rust kernel per version and compares full sheets).

No micro-benchmarks as evidence. A change that doesn't win on the whole sheet is reverted.

## What was ported to Rust (`разработка/kistbox`)

Hot stages of the stroke pipeline were ported from NumPy to Rust with the exact same
floating-point results: masks, noise, film, leveling, spreading, tone, color and the
stroke tail (valik/zona/osel/somknut). The engine keeps computing in float64 exactly
where NumPy did; the Rust side reproduces the same reduction orders.

Traps that cost the most time (all documented by failing bit-exact checks, not theory):

* `ndarray.sum()` and SIMD reductions are not portable — the order of additions must be
  reproduced step by step;
* BLAS `ddot` order is reproduced by calling NumPy's *own* OpenBLAS (`scipy_cblas_ddot64_`)
  through ctypes from the Rust side, so matmul results match bit-for-bit;
* `np.add.reduceat` is "first element, then pairwise" — a plain loop differs;
* the scipy EDT in `_кромка` is not portable and stays in Python.

## Band rendering

A sheet can be cut into N parallel bands with a `halo` overlap and painted by separate
processes. The halo must exceed the brush reach (`--кисть` multiplies absolute pixels),
otherwise fine detail is wiped near every seam; `разработка/гейты.py` checks seam quality.

## Numbers (median, this machine)

| render | vanilla Python | after ports |
|---|---|---|
| 1400 px, one process | 137 s | **63.5 s** (×2.16) |
| 2800 px, 14 bands | 328 s | **218 s** |

Reference presets (2800 px, `app/recipes/oil-bands-2800.json`, key `пресеты_2800`):

| preset | look | halo | time | SSIM | seam SSIM |
|---|---|---|---|---|---|
| `b085_p20` | house look, bold base strokes | 160 px | 218 s | 0.662 | 0.950 |
| `b057_p28` | painterly oil, dense grid | 64 px | 142 s | 0.727 | 0.974 |
| `b040_p40` | pastel-like detail | 48 px | 162 s | 0.794 | 0.994 |

Golden sheets (bit-exact acceptance, used by `pytest app -m slow`):
700 px `5d5a6e4d16b55d4b3a2819963286b4ba`, 1400 px `adbc5ff8f456f4cbea25d664efd84446`.

## Reproducing

```
cd разработка
python verify_native.py      # every Rust kernel bit-exact vs NumPy
python гейты.py              # acceptance gates, includes a full sheet
cargo build --release        # rebuild the kernel inside kistbox/ first if you edit Rust
```

Versions matter: golden renders were taken with numpy 2.2.6 (its OpenBLAS reduction
order is part of the result). Do not upgrade numpy/scipy/pillow in the render interpreter.
