# aibrush-opt

A CPU-optimized fork of [aibrush](https://github.com/neokrasav4ik/aibrush), with a local web studio
for turning photos into oil paintings. You can also paint directly from Python: every stroke
is built from brush hairs, paint and pressure.

**Optimized in Rust.** The hot stroke stages — paint mixing, leveling, rasterization — are
reimplemented in Rust ([`kistbox`](kistbox)) **bit-exactly**: same pixels, no quality trade.
Measured on the same machine: 1400 px single process 137 s → **63.5 s (×2.2)**; a 2800 px
sheet, NumPy single process ≈9 min → **218 s with Rust kernels and 14 parallel bands (×2.5)**.
Post-cleaning of a finished sheet got ~45 % faster the same way. All numbers in
[the table below](#what-this-fork-changes).

**No LLM required.** The engine works as a plain converter: give it a photo, get an oil
painting. The look is not a filter — a physical paint engine computes every stroke from
brush hairs, paint load and pressure: thickness and relief, grooves left by the bristles,
mixing with wet paint underneath, translucent and glazing paint, the ground showing
through thin passages, drying — dry paint is hard and a fresh stroke laid on top of it
behaves differently. Presets run end-to-end from the command line or the studio, no model
in the loop.

**Use it with your agent:** just give your coding agent the URL of this repository and the
image or brief you want it to work on. It can run the supplied presets or write its own
painting script. The web studio is optional.

[Gallery](#gallery) · [What this fork changes](#what-this-fork-changes) · [Quick start on Windows](#quick-start-on-windows)

**For agents:** read [the advice below](#advice-to-whoever-paints-with-aibrush-after-me)
before your first stroke. The Python workflow is in
[`движок/README_ПОЛЬЗОВАНИЕ.md`](движок/README_ПОЛЬЗОВАНИЕ.md), and the reference is in
[`движок/СПРАВОЧНИК.md`](движок/СПРАВОЧНИК.md).

## Gallery

Photo to oil painting: each sheet is one preset command — no operator and no LLM. The fine
`b028_p50`:

<table>
  <tr>
    <td><img src="docs/showcase/source-b028.jpg" width="400"><br><em>source image</em></td>
    <td><img src="docs/showcase/painted-b028.jpg" width="400"><br><em>preset <code>b028_p50</code></em></td>
  </tr>
</table>

The wide-brush `b085_p20` with chunky impasto — another source, painted with post-cleaning
`--чистка 0.7` on:

<table>
  <tr>
    <td><img src="docs/showcase/source-b085.jpg" width="400"><br><em>source image</em></td>
    <td><img src="docs/showcase/painted-b085.jpg" width="400"><br><em>preset <code>b085_p20</code>, wide brush</em></td>
  </tr>
</table>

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

## What this fork changes

- **Bit-exact CPU rendering.** The fork keeps the Python painting API and ports hot stroke
  stages to Rust in [`kistbox`](kistbox), including paint mixing, leveling, and
  rasterization. With a fixed recipe and the pinned dependencies, the standard Rust path and
  its NumPy/SciPy fallback give the same pixels. Stroke finishing also runs over the affected
  window instead of the full stroke frame.
- **Parallel bands and aligned stroke grids.** [`paint_bands.py`](движок/paint_bands.py)
  paints overlapping bands in separate processes and blends them at the joins. The stroke
  grid stays in phase across bands, reducing visible stripes on fine presets. The
  [four classic presets](app/recipes/oil-bands-2800.json), from `b085_p20` to the superfine
  `b028_p50`, use 10–14 bands and 96 px of overlap at 2800 px. Changing the band count or
  overlap changes the painting, not just its speed.
- **Faster optional post-cleaning.** `--чистка 0.7` removes isolated dark specks after the
  sheet is rendered. A Rust sliding histogram replaces the 9×9 brightness median on RGB8.
  Both cleaning masks and both output PNGs match the SciPy result byte for byte. Renders
  with cleaning off are unaffected.
- **Local web studio.** The [studio](app/README.md) provides presets, drag-and-drop or paste,
  a painted loupe, one-shot and queued rendering, and a Photo ↔ Painted comparison with
  downloads. The loupe paints the selected area as a separate tile, not an exact crop of the
  final render. Recent fixes restore startup after a preset-estimate error, reload the photo
  on sheet-size changes, and key the tile cache by sheet scale. Rapid slider events now
  trigger one preview request after a pause, and late responses cannot replace the current tile.

Paired timings on the benchmark machine, not performance guarantees:

| Workload | Before | After |
|---|---:|---:|
| 1400 px, one process: NumPy/SciPy → Rust stroke kernels | 137 s | **63.5 s** |
| 2800 px, same 14-band recipe: NumPy/SciPy → Rust stroke kernels | 328 s | **218 s** |
| 2800×2098, post-cleaning including both PNGs: SciPy → Rust median | 14.70–15.29 s | **8.01–8.38 s** (~45% less time) |

The current 2800 px reference cards show about 134 s for `b085_p20` and 251 s for
`b028_p50`. These are different looks, not a same-recipe speed comparison.

Both cleaning and the in-engine speckle guard (`--кольцо`) are **off by default**. The guard
skips strokes and changes the painting; post-cleaning only replaces detected specks on the
finished sheet.

`--поставщик вектор` batches stroke planning and preserves both the sheet and its journal
with the guard off. The optional single-sheet draft uses a brush pool and spawn workers; it
has a different look from the banded finish. `KIST_ПРИБЛ=f32` is an opt-in approximation
(about 7% faster in the measured finish run, not bit-exact). GPU offload remains experimental
and off by default. The runs, preset timings, golden hashes, and trade-offs are recorded
in the commit history and in the recipe cards under [`app/recipes/`](app/recipes).

## Quick start on Windows

Run these commands in PowerShell from the repository root. Use Python 3.10 to match the
benchmark setup. Skip this step if the project's `.venv` already has the dependencies.

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install numpy==2.2.6 scipy==1.15.3 pillow==12.3.0 fastapi uvicorn python-multipart
```

For the measured speeds, build the optional Rust DLL with Cargo and a Windows C++ linker (MSVC):

```powershell
Push-Location .\kistbox
cargo build --release
Pop-Location
```

The build writes `kistbox/target/release/kistbox.dll`. Without it, the scripts
still run on NumPy/SciPy. Keep the pinned NumPy, SciPy, and Pillow versions to reproduce
the golden hashes. The studio uses `.venv` for rendering unless `AIBRUSH_RENDER_PY` is set.

### Web studio

```powershell
.\app\run.cmd
```

Open [http://127.0.0.1:8123/](http://127.0.0.1:8123/) if your browser does not open
automatically. Drop in a photo, choose a preset, and click **Render now** or add it to
the queue. The studio stores its state and renders in `app/data/`. See the
[studio guide](app/README.md) for controls, API, and tests.

### Command line

Replace `photo.png` with your input path. The example commands run from the repository root:

```powershell
$env:PYTHONPATH = "$PWD\app\windll_patch"
.\.venv\Scripts\python.exe -X utf8 .\движок\paint_copy2.py --src .\photo.png --out .\sheet `
    --side 1400 --seed 5 --fast --без-обзора
```

For the `b085_p20` banded finish:

```powershell
.\.venv\Scripts\python.exe -X utf8 .\движок\paint_bands.py --src .\photo.png --out .\sheet-bands `
    --side 2800 --seed 5 --fast --кисть 0.85 --плотность 2.0 --полосы 10 --ось x --гало 96
```

The output directory contains `copy.png` (with relief lighting), `copy_flat.png` (without
it), and the stroke journal (one per band in banded mode). Add `--чистка 0.7` to enable
post-cleaning or `--без-нативных` to use the NumPy/SciPy fallback. Set `KIST_CLEAN_MEDIAN=0`
to use SciPy for cleaning only.

## License

License: AGPL-3.0 (see LICENSE). Paintings you make with aibrush are yours.

## Support upstream

If aibrush was useful, a few satoshi go here:

```
bc1qppqdavfnkffmdrsq9nypsa2w57jmmeeurv7xew
```
**Upstream engine snapshot:** `a7618e5` (2026-11-28). This is the source revision in [`ВЕРСИЯ`](ВЕРСИЯ), not the fork's current Git revision.
