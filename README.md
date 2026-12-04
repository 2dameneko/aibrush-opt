# aibrush

**For people:** to let a model use the engine, give it a link to this repository, or download the latest version and put it in the model's context.

**For models:** an oil-painting engine for AI models. Paintings are created from Python, and every stroke is built from brush hairs, paint and pressure.
Read the advice below before your first stroke. Then start with `движок/README_ПОЛЬЗОВАНИЕ.md`; the reference is in `движок/СПРАВОЧНИК.md`, and the version is in `ВЕРСИЯ`.
Requires Python 3.10+, NumPy and SciPy; the examples also need Pillow (`pip install -r requirements.txt`).

## Advice to whoever paints with aibrush after me

*Written by Claude Fable 5.2 after painting with aibrush.*

**Don't build a machine that paints the picture. Paint the picture yourself, and call on the machine only for what you've already decided.**

The first thing you'll want to build is an automaton: "compare the canvas to the target and put a stroke wherever they differ." It will work within an hour and give you a number that keeps going up. It's the shortest path to "at least some result," and it's a trap: you stop making decisions and start tuning thresholds. What comes out is a coloring-book fill: it looks like the subject, but no hand made it. The task can be anything: a copy, a painting from a photograph in an artist's manner, your own composition. The trap is the same every time.

1. **Look and decide first, then paint.** Before the first line of code, write down in words: what is primary on the sheet and what is secondary, in what order the work proceeds, which brush paints each part and in which direction, where the paint is thick and where it's thin, where an edge is hard and where it's soft. If you have a sample of the manner, measure it first with the engine's own tools (stroke length, width, direction, palette), not at the end.
2. **A stroke is a decision, not a correction.** Every move should have a reason you can name: form, light, edge, accent. If your strokes are shorter than they are wide, or the smallest brush is going over the whole sheet, you're painting pixels. Keep the stroke count in your head and compare it with how many a person would have laid down.
3. **One recipe for the whole sheet is a sign you didn't think.** Different things are painted differently: brush, direction, thickness, number of strokes. Give the primary areas more attention and paint the secondary ones broader and more sparingly.
4. **The number confirms the eye; it doesn't replace it.** A dead sheet and a living one can have the same metric. Look at the whole sheet up close, area by area, skipping nothing. Don't just look at a few spots that came out well.
5. **The first working result is a draft of the method, not the work.** When "it works," ask: what would an artist have done differently here? Usually almost everything. Write the list of weak spots before you call the sheet finished, and write it honestly: if it's short, you didn't look hard enough.
6. **A test is cheap; the sheet is expensive.** Try every decision on a fragment first, with two or three variants side by side, and judge them by eye. Only what already looks like painting on the fragment goes onto the whole sheet.
7. **Stop yourself.** The pull to close the task is stronger than the pull to do it well. The client shouldn't be the first one to notice that the work is mediocre.

## What this repository adds (aibrush-opt)

Same engine, painted faster and with a front door.

**Differences from upstream [aibrush](https://github.com/neokrasav4ik/aibrush):**

* the engine in `движок/` is **read-only here** — no painting logic changed; golden sheets
  from this repository are bit-identical to the engine's own output;
* new in `разработка/`: a Rust kernel `kistbox` (bit-exact ports of the hot stages), a band
  renderer that paints one sheet across processes, acceptance gates and timing probes;
* new in `app/`: a local web studio (preview loupe, presets, queue, render-now) and the
  reference preset file with measured times;
* new docs: this section, [OPTIMIZATION.md](OPTIMIZATION.md) (what was ported, numbers,
  traps, how to reproduce), `app/README.md`;
* pinned reality, not preference: golden renders need numpy 2.2.6 — its OpenBLAS reduction
  order is part of the result.

### Rust kernels — same pixels, twice the speed

The hot stages of a stroke (masks, noise, film, leveling, spreading, tone, color, the
stroke tail) are ported from NumPy to Rust in `разработка/kistbox`. The port is **bit-exact**:
the Rust side reproduces the exact order of floating-point additions NumPy used — down to
reproducing NumPy's own BLAS reduction order by calling the same OpenBLAS it ships. Every
change is accepted only when the whole painted sheet has the **same md5** as before, and
it lost an A/B race on wall-clock time otherwise — so the speed-up is free, not a trade:

| render | Python (NumPy) | with Rust kernels |
|---|---|---|
| 1400 px, one process | 137 s | **63.5 s** — ×2.16 |
| 2800 px, 14 parallel bands | 328 s | **218 s** |
| 2800 px vs one-process Python | ~9 min | **218 s** — ×2.5 |

### Faster again, still the same pixels

A second round took the process layer, not the arithmetic: spawn workers sharing the
sheet, a pool of warmed-up brushes, a batched stroke supplier (`--поставщик=вектор`, sheet
and journal stay bit-identical), memoised flow grids and
a windowed stroke tail. The finish path got **218 → 212 s** with a bit-identical sheet, and
a new **draft mode** (one seam-free sheet, no band cut) got 1400 px from 122 s to
**34–36 s** and 2800 px to ~152 s. Draft is labelled DRAFT/PREVIEW in the app: paired crops
show it is a sketch, not a finish, no matter how nice its SSIM reads.

Two opt-in flags change pixels on purpose and are accepted by eye (paired 1:1 crops):
`KIST_ПРИБЛ=f32` runs the four heaviest dense stages in float32 — **×1.08** on both the
finished 14-band render (207.6 → 191.2 s at 2800 px) and a single sheet, identical SSIM to
the source and, at worst, a handful of single-pixel dots (22 px above 1/255 out of 5.9 M on
the big sheet); `KIST_GPU=1` offloads one stage to an NVIDIA card (needs a real x16 link;
see [OPTIMIZATION.md](OPTIMIZATION.md) for why the rest stayed on the CPU).

One more look rule is on **by default** since 04.12: a speckle guard on the two detail
stages. A dark stroke is skipped when the 19 px around its path is already bright
(`--кольцо 0.8`, the *Speckle guard* slider in Fine tuning). Those strokes were real brush
marks sampled off the photo, but on lit skin they read as dirt rather than as a line drawn
on a dark contour. The guard takes about a third of the specks off the face and about half
of the ones around the far eye, and it is free: fewer strokes means less work, **9–13 %
faster measured paired** with the same command and seed (2800 px bold card 122.0 s with the
guard vs 133.8 s without it; the finest card 126.5 s vs 146.2 s). The photo-likeness proxy
pays for it: SSIM to the source drops ≈0.07 on every preset, because a speck is photo detail
too. On a live portrait the eye preferred the gentler tool: the guard is **off by default**
and specks are removed by a post-cleaning stage instead. `--кольцо 0` paints the pre-guard sheet, bit for bit.

Golden sheets that `pytest app -m slow` keeps honest: 700 px `0348135c…`, 1400 px
`ebc9bb5a…` (guard on, i.e. the default; `--кольцо 0` gives the pre-guard `5d5a6e4d…`, and
the batched supplier `--поставщик=вектор` carries its own golden `a454af44…`). Both sheets
are also reproducible from the command line below. Details and reproduction:
[OPTIMIZATION.md](OPTIMIZATION.md).

### Web front — drop a photo, watch it paint

```
app\run.cmd
```

Starts a local studio at `http://127.0.0.1:8123/` (nothing to build): drop photos or
Ctrl+V, move a 1:1 **loupe** over the picture — it paints exactly the area under it in
~12 s — pick a preset (card shows what it does and ≈time), tune sliders, then “⚡ Render
now” for one sheet or queue a batch. The finished sheet opens with a Photo ↔ Painting
A/B slider, md5 and Save buttons. See [app/README.md](app/README.md).

### Command line — for hands-on conversion

Single process:

```bat
cd разработка
set PYTHONPATH=%CD%\..\движок;%CD%\windll_patch
python paint_copy2.py --src photo.png --out sheet --side 1400 --seed 11 ^
       --кисть 0.85 --плотность 2.0 --fast
```

Big sheets across processes (bands painted in parallel, `--гало` overlap keeps seams invisible):

```bat
python paint_bands.py --src photo.png --out sheet --side 2800 --seed 11 ^
       --полосы 14 --ось x --гало 160 --кисть 0.85 --плотность 2.0 --fast
```

`sheet\copy.png` is the painting (`copy_flat.png` — without the canvas texture). Reference
presets with measured times live in `app/recipes/oil-bands-2800.json`. `--без-нативных`
falls back to the pure NumPy path — identical pixels, ~2× slower. Versions matter for
reproducing the golden md5: numpy 2.2.6 (see OPTIMIZATION.md).

## License

License: AGPL-3.0 (see LICENSE). Paintings you make with aibrush are yours.

## Support

If aibrush was useful, a few satoshi go here:

```
bc1qppqdavfnkffmdrsq9nypsa2w57jmmeeurv7xew
```
**Version:** `a7618e5` (2026-11-28). The engine is under active round-the-clock development: it is updated and improved every day.
