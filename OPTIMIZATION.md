# Optimization notes (aibrush-opt)

English summary of what this fork changes and how to verify it. The working journals
of this effort are kept locally; this file is the public digest.

## The rule

Every change to the engine or the pipeline is accepted only when:

1. the **default path is bit-exact** — same md5 as the reference render. This is a
   mechanical regression gate, not an aesthetic demand; and
2. it actually wins on wall-clock time in an A/B run of HEAD vs the working tree
   (`разработка/ab_tail.py` rebuilds the Rust kernel per version and compares full sheets).

Changes that are allowed to change pixels (approximations, draft modes) are accepted by
**eye**: paired 1:1 crops of the same region, old vs new, side by side, plus SSIM/|Δ|
against the reference sheet. A metric alone never closes an acceptance; averages hide the
one pixel that is visible. Wall time is only ever measured by alternating the two builds
(single runs drift ~10 % on this machine).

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
* the scipy EDT in `_кромка` is not portable and stays in Python;
* a ctypes pointer taken from a **temporary** NumPy array (`ptr(np.ascontiguousarray(a,
  np.float32))` inline in the argument list) points at memory that is already freed when
  the kernel runs — hoist casts into locals;
* after editing Rust, rebuild `target/release`. A stale dll makes a feature flag silently
  degrade to the old path, and "identical md5" then means the new code never ran.

## Band rendering

A sheet can be cut into N parallel bands with a `halo` overlap and painted by separate
processes. The halo must exceed the brush reach (`--кисть` multiplies absolute pixels),
otherwise fine detail is wiped near every seam; `разработка/гейты.py` checks seam quality.

**Halo is part of the recipe's identity, not a speed knob** (measured 04.12, 2800 px / 14 bands).
The stroke plan is computed from the band *crop*, not from sheet coordinates — the underpaint
runs "long passes across the sheet" from the canvas width, so changing the halo re-lays the
whole plan of every band. Any halo below the recipe value paints a *different picture*: 99.9 %
of pixels change (seam rows included, max Δ 206), while the seam itself stays invisible. What
the halo does buy is wall, almost linearly with crop area:

| halo | crop | work multiplier | wall | SSIM to source | worst seam step |
|---|---|---|---|---|---|
| 160 | 520 px | ×2.49 | 210.7 s | 0.6087 | 1.00 |
| 120 | 440 | ×2.11 | 172.1 s (−18 %) | 0.6144 | 0.93 |
| 96 | 392 | ×1.89 | 149.4 s (−29 %) | 0.6127 | 0.93 |
| 80 | 360 | ×1.74 | 140.9 s (−33 %) | 0.6086 | 0.93 |
| 48 | 296 | ×1.45 | 114.1 s (−46 %) | 0.6017 | 0.95 |

So the 160 px halo the bold preset shipped with until 04.12 (`brush reach 73 px`, ×2.19 margin)
is an outlier next
to the thin presets (54/64 and 29/48). Cutting it is a legitimate *new preset* with its own
golden hash — quality is flat within 0.013 SSIM and no seam becomes visible — but it cannot
accelerate the existing golden sheet. Making the halo a true knob requires anchoring stages 1–4
to sheet coordinates (`paint_copy2.py`, not the engine); that changes every golden hash once.

**Band count: 10, not 14** (measured 04.12, 2800 px, 96 px halo, one run per point; 10 was run
twice and reproduced its sheet). More bands are *less* work per sheet but *slower*: past ~10
concurrent band processes the machine saturates memory bandwidth, so every band slows down by
more than the saved halo work.

| bands | crop | work × | wall | slowest band |
|---|---|---|---|---|
| 6 | 659 px | ×1.34 | 153.9 s | — |
| 8 | 542 | ×1.48 | 140.3 s | — |
| **10** | **472** | **×1.62** | **136.3 / 138.3 s** | 134 s |
| 12 | 467 | ×1.75 | 146.1 s | 142 |
| 14 | 392 | ×1.89 | 151.2 s | 147 |
| 16 | 367 | ×2.03 | 161.2 s | 157 |
| 20 | 332 | ×2.30 | 179.5 s | 175 |

The tell is that the *fastest* band takes ~110 s at both 472 px and 392 px: per-band cost is
dominated by contention, not by crop width, while the total of band times grows with the band
count. Below 10 there are too few processes to fill the 20-core machine (6 → 154 s).

Because the model still assumes per-band cost scales with crop width, it is honest at 2800 px
and **under-predicts big sheets**: three 6000×4496 renders on 04.12 measured 572 / 536 / 604 s
against 493 / 473 / 562 predicted (+7…+16 %), and the same source resized to height 2880
(sheet 3843 px) measured 270.9 / 253.0 / 272.3 s against 230 / 219 / 254 predicted
(+7…+18 %). Two independent large sides, one sign — the formula is a lower bound above 2800 px.
The hint under the slider quotes the measured 9–10 min for 6000, not the model's 8.2.

Both finish presets (`b085_p20` and its f32 twin) ship 10 bands since 04.12; that is yet another
different sheet and yet another golden hash. The `Bands` slider stays under Fine tuning, so the
old 14-band cut can still be reproduced by hand.

## Process-level speedups

Everything behind a flag; the default path stays bit-identical to the numbers below.

* **spawn workers** sharing the sheet through shared memory (Windows spawn, not fork);
* **brush pool** — workers keep warmed-up brushes (`--пул-кистей K`);
* **stroke supplier** in batches (`--поставщик=вектор`) — stages 2–4 build the stroke plan
  in 4096-point chunks instead of one Python loop per stroke: ×4 on its own time, the sheet
  *and* the stroke journal stay bit-identical (21 recipes re-verified twice, single-sheet
  *and* banded, including after the windowed splat became the default). Its wall effect is
  recipe- and load-dependent: the pooled multichunk style measured −3.9 % and −3.4 % on two
  days (consistent), a thin single-sheet style −4.3 % once and −0.8 % on a re-run, and on the
  coarse banded finish a paired check found no measurable gain (+1.4 % by minima, −0.9 % by
  median). Treat it as free but not a promise; the remaining host time is the engine queue,
  not the plan;
* **memoised** flow grid and shims;
* **band stroke order** (`--порядок полосы`) — strokes are emitted in band order, which
  is what made single-sheet drafts usable;
* **windowed splat and windowed stroke tail** (`P10`/`P13`, the default since 03.12) — the
  splat step and every tail stage run over the returned splat rect instead of the whole
  frame; sheets and journals stay bit-identical (gates G0/G2/G3/G5), −2.2 % on the pooled
  draft, −3.9 % on the banded finish. The old whole-frame path stays available with
  `KIST_SPLAT_RUN=0`.

| render | before | after | note |
|---|---|---|---|
| 2800 px, 14 bands (finish) | 218 s | **195 s** | bit-identical sheet (`36e4fde5`, seed 11) |
| 1400 px, single sheet, draft | 122 s | **34 s** | ×3.6, seam-free single sheet |
| 2800 px, single sheet, draft | 218 s | **140 s** | draft: sketch-level SSIM, not finish |

Draft modes are labelled DRAFT/PREVIEW in the app. The finish path stays banded: paired
crops showed single-sheet drafts are visibly coarser, however good their SSIM looks.

## Approximations (`KIST_ПРИБЛ`)

`KIST_ПРИБЛ=f32` runs the four heaviest dense stages in float32 (leveling, mixing,
un-leveling, spread-through). Measured on real captured calls: ×1.34–1.79 per kernel.
Whole-sheet effect depends on how much of the wall those stages own: with only `leveling`
converted it was ×1.03, with all four ×1.077 on a 1400 px single sheet (65.4 → 60.7 s) and
**×1.073 on the finished 14-band 2800 px render (194.8 → 181.6 s, card command, paired)**.
Against the golden
sheet the picture is the same: SSIM to the source is identical to four decimals (0.6604 on
both paths, avg |delta| 12.92 on both), repeats stay deterministic. Pixel-wise, 700/1400 px
sheets move by at most 1/255 (0 pixels above 2/255); the big 2800 px band sheet differs in
3931 of 5 874 400 pixels, 22 of them by more than 1/255 and **4 isolated pixels by more than
5/255 (max 22/255)** — single-pixel dots at stroke edges where rounding flips a clip. The
owner looked at paired 1:1 crops and saw no difference, so the path is accepted for drafts,
previews and a dedicated `fast_finish_2800_f32` preset. It is still not the default: the
golden md5s belong to float64.

`KIST_ПРИБЛ=iir` additionally replaces the FIR box blur with a recursive (van Vliet)
Gaussian. The kernel is correct (σ exact, unit mass) and wins ×1.35–1.41 on single boxes,
but the dominant stage is a 24-channel fused K/S box where recursion does not help, so it
adds ~1 % and is measurable in crops (max 40/255). Built, flagged, not enabled.
`тон_борозды` is deliberately not converted (×0.94 — it is bound by transcendentals, not
by the float type).

## Tried and rejected

Measured on a quiet machine, paired A/B, discarded anyway — recorded so nobody re-pays for
them:

* **Rust stroke tail** (`R2`): the whole tail of a stroke (assemble fields → cut the film →
  blob settling → relief → sag → level → merge → edge) moved into one Rust call with a
  Python twin of the same lines. 47 541 strokes per pooled sheet taken by the kernel, zero
  fallbacks, sheet and journal bit-identical; isolated stages ran ×1.85–5 faster. Wall:
  **+0.8 %** on the pooled 2800 px draft, **+2.3 %** on a 1400 px single sheet (coverage
  there is 100 %) — ctypes marshalling and the untouched second half of the tail eat the
  win. Code kept in `разработка/эксперименты/r2_хвост/`, engine hooks reverted.
* **queue depth ×4** (`+2.7 %`) and **batched task sender** (`−0.5 %`, halves host send time
  but leaves the sheet waiting): every cheap host-side measure together caps at **−3.9 %**.
* **Rust queue policy** (`R3`, not written): the "44–50 % idle" from the profiler turned out
  to be host time, not idle workers. Counting empty worker slots × their duration gives
  **0.2 % of wall** — with all 8 workers busy the host is waiting for real computation, and
  the dependency rules themselves account for <0.3 %. Dropping tile-snapped dependency edges
  changed nothing (−0.2 %, bit-identical sheet); estimating the stroke rect on the host to
  skip the rect round-trip failed its own correctness gate (a flat brush trails tens of
  pixels beyond the point path, so no cheap superset exists). What actually couples the two
  halves is 8 KB pipes that hold exactly one task — which the existing batched sender fixes
  on the transport and still cannot move wall. Lesson recorded: only measures that reduce
  work on **both** sides at once can move wall on this pipeline.
* **float32 IIR blur** instead of the FIR box: correct kernel, ~1 % *slower* on the sheet,
  visible in crops. See above.

## GPU

Measured, then left behind `KIST_GPU=0` (default). Per-call results on an RTX 5090 with a
real x16 link: pinned PCIe 22.8/26.5 GB/s, splat ×35.7 resident, box convolutions
×407–812, kernel launch 3.1 µs — the kernels themselves are a clear go. The whole sheet
was not: the dense stages are 100 k small calls per sheet, so per-call latency over WDDM
eats the win (one stage offloaded = ×1.05 wall), and the architecture has to be a single
CUDA-context owner process (14 band processes with 14 contexts serialise in the driver).
On this board the lower slots negotiate **x1**, so both 3090s and the 4090 capped at
1.5 GB/s and the verdict was NO-GO until the link is fixed.

The per-call branch is now closed on the boot card with clean pairs (04.12, quiet machine,
alternating default/GPU twice, link sampled every 0.9 s): 1400 px single sheet **+20.4 %**
wall, 2800 px banded finish **−0.5 %** by minima (−1.5 % by median, i.e. nothing), and the
banded GPU sheet is not even reproducible — two runs with identical inputs produced two
different sheets (`19e9160a` vs `602afbe4`), while the single-sheet path was repeatable.
The client's own counters explain it: 12 418 dense-stage calls, 1108 on the device (9 %),
**72.5 s of waiting for the card against 17.1 s of CPU kernel time saved**. The link was
x16 under load (gen 4 in 47 samples, gen 1–2 while idle), so the bus is not the limit — the
granularity is: bands chop each dense window below the "don't bother" threshold, so on the
2800 px finish only 18–25 of 2 000–2 900 calls ever leave the CPU. What survives is the
resident design (frame and planner inside one owner process), which is a separate mode, not
a flag.

## Speckle guard on the detail stages (`--кольцо`, off by default)

Symptom: dark dots and short dashes sitting on lit skin (face, the far eye) that read as
dirt. They are not sensor noise, not holes in the nap, not a blur artefact: every counted
dot lies under a real stroke of stage 3 (letters) or stage 4 (accents) — the engine sampled
a dark photo pixel and laid it where the canvas around it is bright. Median filter, blur,
colour clamping and another preset do not fix it, because those strokes are legitimate
output of the stage. A rule *of the stage* was built and measured (below) and is
available as `--кольцо`; the accepted cure stayed a post-processing stage
(`--чистка`, next section), because the rule also flattens the skin.

Rule: before a stage 3/4 stroke is laid, sample surround brightness along its path in a
19 px window; when the mean is above the threshold, the stroke is skipped (mode `пропуск`,
the default) or painted in the surround colour instead (mode `цвет`,
`KIST_КОЛЬЦО_РЕЖИМ=цвет`). Both stages read `--кольцо` / `KIST_КОЛЬЦО`. The rule is
OFF by default (`0`) — that is the golden sheet; `--кольцо 0.8` turns it on.

Fan over thresholds, 1400 px test sheet, counts of remaining specks (whole frame in light
surrounds / face / far eye):

| threshold | light | face | far eye |
|---|---|---|---|
| off | 3017 | 572 | 230 |
| 0.90 | 2348 | 439 | 141 |
| **0.80 (accepted)** | 2105 | 431 | 117 |
| 0.70 | 1683 | 298 | 91 |

0.70 is cleaner but starts eating thin dark strands lying on the light background (hair),
so 0.80 is the setting to use when the lever is wanted. The `цвет` mode at 0.70 keeps the drawing and removes less dirt
(2389 / 429 / 166); it is a lever, not the base. Wall time does not grow — the guard only
removes work (see the numbers below).

The cost is the photo-likeness proxy, measured paired (same command, same seed, one run
with the guard and one right after it with the default, i.e. the rule off, 2800 px cards):

| preset | guard on | guard off | wall | SSIM on | SSIM off |
|---|---|---|---|---|---|
| `b085_p20` | 122.0 s | 133.8 s | −8.8 % | 0.5431 | 0.6177 |
| `b057_p28` | 115.5 s | 129.6 s | −10.9 % | 0.6488 | 0.7271 |
| `b040_p40` | 126.5 s | 146.2 s | −13.5 % | 0.7259 | 0.7936 |

The thinner the brush (more strokes per sheet), the more the guard saves. The proxy counts
a removed speck as lost photo structure — it was sampled off the photo, after all; the eye
counts it as removed dirt. Both figures are in the preset cards. The `--кольцо 0` runs of
this control hashed byte-identical to the pre-guard canon sheets (`b085_p20`: `2a4e4b53…`),
which is what the goldens in `app/tests/test_golden.py` pin in both directions.

One consequence for the batched stroke supplier: the skip happens before the brush pulls
its random numbers, so the rng stream shifts and `--поставщик=вектор` no longer paints the
bit-identical sheet. Its sheet is still deterministic and has its own golden (`a454af44…`
at 700 px); with `--кольцо 0` both suppliers are byte-identical again (`5d5a6e4d…`), and
that is what `app/tests/test_golden.py` pins (with the rule off, which is the default,
the two suppliers are the same sheet again).

## Post-cleaning the finished sheet (`--чистка`, opt-in)

The accepted fix for specks is a stage AFTER the sheet, not a rule inside the brush. A
speck is an isolated dark blob that sits in a BRIGHT surround; lashes, eyeliner, hair
contours and stroke edges sit in dark ones, so the surround test — not size or shape — is
what separates dirt from drawing. `разработка/чистка_крапин.py` runs two passes, both
accepted by eye on a live frame (03.12):

| pass | takes | protects |
|---|---|---|
| `а` | dots up to 40 px, only where the local median is bright (>150), never glued to a bigger dark shape (×1.5) | lashes, stroke edges, dark graphic |
| `кольцо` | blobs up to 150 px, aspect ≤ 5, whose 7 px ring is ≥ 70 % bright pixels (>150) | the eye outline, snow, hair |

Every hit is replaced by the local median of COLOUR in a 9 px window — the smooth paint
around it. No blurring, no seams, untouched pixels stay byte-identical, and the region-wise
median is bit-identical to a full-frame median (`разработка/проверка_чистка.py` checks it).
Both pipeline scripts take `--чистка ПОРОГ` (0.7 accepted, 0 = off), run the detector on
`copy_flat.png` (no light in it, so the surround test is honest) and apply the same masks,
pass by pass in the same order, to `copy.png` after the bands are stitched — cleaning band
by band would decide differently at the joins.

What it costs and what it buys:

* on the 2800 px card: replacement over target regions 2.8 s against 10.0 s for a
  full-frame median (bit-identical, checked); both sheets, both passes and both PNG writes
  together 15 s;
* on the live 3843×2880 frame (counts from the same detector, i.e. "work left for the
  stage"): face 2800 → 331, far eye 916 → 106 on the bold preset; 2291 → 246 / 726 → 91 on
  the mid one; 2327 → 140 / 754 → 41 on the fine one;
* the engine-side guard above removes 57–72 % of those specks and costs no extra pass, but
  it rewrites the skin everywhere: fewer short working strokes, smoother skin, thin dark
  strands on light background eaten at 0.70. Post-cleaning leaves the brushwork and only
  touches the blobs. That is why the guard is off by default and this stage is the
  recommended way (owner's call, 04.12).

Standalone: `python -X utf8 чистка_крапин.py --in <каталог>` (rewrites `copy*.png`) or
`--src лист.png --out чистый.png`.


## Numbers (median, this machine)

| render | vanilla Python | after ports |
|---|---|---|
| 1400 px, one process | 137 s | **63.5 s** (×2.16) |
| 2800 px, 14 bands | 328 s | **218 s** → 212 s (process pool) → **195 s** (windowed splat) → **151 s** (96 px halo) |
| 2800 px, 10 bands | — | **137 s** (96 px halo + 10 bands, 04.12) → **122 s** (speckle guard on, 04.12; paired `--кольцо 0` in the same session: 133.8 s, so the guard itself is −8.8 %) |
| 1400 px, one process, guard on | — | **54 s** (the guard removes strokes; same command, seed 5) |
| 2800 px draft (one sheet, pool 8 + spawn) | — | 140 s → **127 s** f64 / **122 s** f32 (guard on, 04.12) |

Reference presets (2800 px, `app/recipes/oil-bands-2800.json`, key `пресеты_2800`), re-shot
04.12 with the speckle guard on — times from the app's own command builder, SSIM from
`разработка/лист_метрики.py` on the same sheets:

| preset | look | halo | bands | time | SSIM | seam |
|---|---|---|---|---|---|---|
| `b085_p20` | house look, bold base strokes | 96 px | 10 | 134 s | 0.618 | 1.015 step |
| `b057_p28` | painterly oil, dense grid | 64 px | 14 | 130 s | 0.727 | 0.974 SSIM |
| `b040_p40` | pastel-like detail | 48 px | 14 | 146 s | 0.794 | 0.994 SSIM |

Times re-measured 04.12 with the app's own command builder (`разработка/ab_карточка.py`
runs `схема.команда` + `схема.окружение_джоба`, i.e. exactly what the *Run* button does);
the sheets from those runs are the golden band hashes `2a4e4b53…`, `98c3248c…` and
`49de3cb1…` (rule off, the default). The same commands with the guard lever at 0.8 gave
122.0 / 115.5 / 126.5 s and SSIM 0.5431 / 0.6488 / 0.7259 (see the guard section above).
The bold preset moved to a 96 px halo and 10 bands on 04.12
(see the band-rendering section above); its seam figure is the measured column-step ratio
across the 9 seams (invisible below 1.5), while the thin presets keep their older seam SSIM.
The cumulative effect of those two moves on the SSIM-to-source proxy is −0.044 (0.662 →
0.618): both paint a *different* sheet, the proxy sees a little less photo-likeness and a
little more brushwork, and only the eye can judge whether that is the intended look — the
gallery in `разработка/out/_coord/гало_визуал/` holds the before/after pair.

Golden sheets (bit-exact acceptance, used by `pytest app -m slow`), all with the guard
off, i.e. the default: 700 px `5d5a6e4d16b55d4b3a2819963286b4ba`, 1400 px
`adbc5ff8f456f4cbea25d664efd84446`. With `--кольцо 0.8` the same commands give other
sheets — `0348135c…` at 700 px, `ebc9bb5a…` at 1400 px — and the test pins those too.
Two more slow goldens pin the speed levers: under `KIST_ПРИБЛ=f32` the sheet is
`f2c1c91033db3e550a4e30e76c1ce5f7` (its own stable hash) while `copy.jsonl` stays the
*golden* journal byte-for-byte — f32 moves pixel values, never a decision (stroke order,
positions and tone recorded in the journal are unchanged; on the band path all 14
per-band journals, 62 MB, hash the same under f32 and f64). So the journal-based editor
features and every journal gate keep working with the approximation on, and only
`copy.png`/`copy_flat.png` need their own hashes. `--поставщик=вектор` must give the same
golden sheet as the per-stroke planner (`5d5a6e4d…`); under the guard it gets its own
deterministic sheet, `a454af44…` at 700 px, and the test asserts both facts.

## Reproducing

```
cd разработка
python verify_native.py      # every Rust kernel bit-exact vs NumPy
python гейты.py              # acceptance gates, includes a full sheet
cargo build --release        # rebuild the kernel inside kistbox/ first if you edit Rust
```

Timing discipline: give a probe a timeout of ~3× its expected runtime (700 px ≈ 17 s,
1400 px ≈ 60 s, 2800 bands ≈ 195 s) and treat a run that takes 2× its baseline as a bug
report, not noise.

Versions matter: golden renders were taken with numpy 2.2.6 (its OpenBLAS reduction
order is part of the result). Do not upgrade numpy/scipy/pillow in the render interpreter.
