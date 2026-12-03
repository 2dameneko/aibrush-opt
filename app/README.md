# Brush (Кистью) — local oil-painting studio

Web front for the pipeline (`разработка/paint_copy2.py` / `paint_bands.py`):
drop a photo → presets and sliders → **the loupe window paints what is under it** →
“⚡ Render now” for one sheet or “Add to queue” → “Run queue” for a batch. One user,
everything on `127.0.0.1`; the app never changes the engine — it only builds the command
line and runs it as a subprocess.

Code and comments are Russian (the engine's own language); **all interface text is English**.

## Running

```
app\run.cmd
```

Opens `http://127.0.0.1:8123/` in the browser. Static files and API come from one
process (FastAPI + uvicorn); state lives in `app/data/app.db`.

* The server runs on the project's persistent `..\.venv` (numpy 2.2.6 / scipy 1.15.3 /
  pillow 12.3.0 + fastapi/uvicorn/httpx/pytest/python-multipart).
* Painting ALWAYS happens in a separate interpreter `RENDER_PY` (`app/config.py`; default:
  the venv the reference md5s were taken on, override with `AIBRUSH_RENDER_PY`). Do not
  upgrade its libraries: sheet bit-exactness depends on numpy 2.2.6's OpenBLAS reduction
  order. Both versions are written to each job's `окружение.txt`; in the UI they hide
  behind ⓘ in the header corner.

## Screen and gestures

* **First screen**: four preset cards (human name + one line of what it is + ≈time),
  two main sliders (`Brush size`, `Stroke density`), the photo
  in the viewer, the queue. Everything else (`Sheet size`, seed, `Bands`, `Cut axis`,
  `Seam overlap (halo)`, `Speckle guard`, `Stages`, fast, order, ground, “Seam preview”,
  “Show band grid”)
  sits under a collapsed **Fine tuning**. Preset internals and a “what happens if you drag
  right” hint live in titles/labels. The halo is a technical knob: it does not fine-tune
  the same picture, it picks a different stroke layout (see `OPTIMIZATION.md`), so it is
  deliberately not on the first screen.
* **Speckle guard** (Fine tuning, 0.80 by default): the two detail stages skip a dark
  stroke when the 19 px around its path is already bright — that is dirt on lit skin, not a
  line on a dark contour. 0 restores the pre-04.12 sheet exactly; both sheets are golden-
  pinned. It is a look knob with a real cost, so it is not on the first screen either: the
  photo-likeness proxy drops ≈0.07 while the render gets 10–15 % faster (`OPTIMIZATION.md`,
  “Speckle guard”).
* **The background around the picture is mid gray `#7f7f7f`**, not black: on black the
  warm oil palette looks different and a color judgment error is guaranteed.
* Adding a picture: drag file(s) anywhere into the window (several at once works — the
  last one is selected; non-images are politely refused) · **Ctrl+V** from the clipboard ·
  **Browse** button · a path on disk. Dropping straight onto the viewer replaces the
  picture with the current settings. Files live in `app/data/uploads` — the list survives
  restarts.
* Thumbnails: click = select (highlight frame), keyboard Tab+Enter, × = delete
  (`DELETE /sources/{id}`; an uploaded file leaves the disk when nothing else points at
  it), hover shows the file name. Deleting a source also dims the loupe and the result.
* **Viewer = the photo only** (1 screen pixel = 1 sheet pixel): drag to pan · wheel to
  zoom · Space fits · arrows nudge (Shift = pixel step). The red band-cut lines appear
  only with the “Show band grid” toggle in Fine tuning.
* **Loupe** (key L): a floating `512 px` square with its own canvas. It shows exactly the
  area under it, but painted: a tile of `R = clamp(round(S/z), 256, 1024)` world pixels,
  displayed in the window at scale `S/R`. Drag anywhere inside = move the center (a live
  photo crop while dragging, repaint debounced ~400 ms after release); wheel OVER the
  loupe = window size, outside it = photo zoom; −/+ buttons and the size in its header.
  Status badge: “painting… ≈12 s” with a spinner. Finished tiles are kept in a client
  LRU cache keyed by `X-Preview-Key`; changing a preset/slider repaints the window with
  stale requests cancelled (`/preview/cancel`); “R” repaints manually.
* **⚡ Render now** — one sheet immediately, through the same job+worker: the button shows
  progress (“rendering… band 3/14 · ≈24 s left”, “queued behind 1”). The finished sheet
  opens in the same viewer: a **Photo / A/B / Painted** switch at top right, the dashed
  A/B line drags (photo left, painting right). Below the viewer — a result card: name ·
  md5 · time, “Save sheet” (`copy.png`) and “Save flat” (`copy_flat.png`) as download
  links, and “Open folder”. Before the first render the A/B/Painted switch is hidden —
  there is nothing to compare yet.
* Waiting: sliders and dragging stay live, stale previews are cancelled. Slider debounce
  ~700 ms, loupe ~400 ms after release.
* Presets are keys 1–4; “Add to queue” is Enter; “Seam preview” (in Fine tuning) paints a
  strip across a band border — the only way to actually see the halo effect. The queue
  header shows a total estimate (“Queue · 2 waiting · ≈1.8 min”).

## Fast draft mode (brush pool + spawn workers)

**Draft/preview mode — faster, looser brushwork, not the finished look.** The fourth
preset card **Fast draft** paints one whole sheet in a single `paint_copy2` pass with
brush copies pooled over worker processes: `--пул-кистей 8` + `--cores 8` +
grid order `--порядок полосы` + env `KIST_SPAWN=1` (the last three knobs are also
exposed under *Fine tuning → Speed*; all off = classic behaviour, sheet bit-identical).
Measured 127 s at 2800 px (04.12) — **no longer faster** than the 122 s 10-band cut, so
pick it for the single-sheet look (no band seams, looser brushwork), not for speed. Use it to look at a
photo quickly and pick composition/seed; **the band presets (cards 1–3) stay the
default path for final renders.**

Draft is **not a worse band sheet — it is a different kind of sheet**. Bands re-paint
the halo overlap (a cross-faded double pass) and that smoothing is free; the draft
therefore reads as a live sketch stage of the same brush (measured SSIM to source
0.48–0.62 depending on preset vs 0.66 for the band canon — in crop comparisons owners
read the single-sheet pool look as too coarse for a finished picture). Quick
underpainting → draft; finished look → bands. An honest artistic choice, not a defect.
Recipe with all measurements: `app/recipes/fast-draft-2800.json`.

Mechanics worth knowing:

* The pool flags exist only for `paint_copy2.py`; the band pipeline never receives them,
  and presets without them produce exactly the old command line.
* `KIST_SPAWN=1` makes the engine re-import the driver script inside every worker, so a
  driver must have the `if __name__ == '__main__':` guard — `paint_copy2.py` has one, and
  the app itself only ever runs renders as subprocesses, so uvicorn is unaffected.
* The pool keeps up to ~6.8 GB of resident workers at 2800 px — fine on a 64 GB machine,
  lower `Brush pool` on smaller ones (the slider and the recipe card say so too).

## Approximate kernels and stroke supplier (two extra speed levers)

Under *Fine tuning → Speed* there are two more opt-in levers on top of the draft mode.
Both default to the classic bit-exact path (`нет` / `лист`) and both are part of the
preview cache key, so a tile painted under them never masquerades as a classic one.

* **Approximate kernels** (`Приближённые ядра`, `нет`/`f32`) → env `KIST_ПРИБЛ=f32` on the
  job (`схема.окружение_джоба` → `config.окружение_рендера`); no command-line flag. The four
  heaviest dense stages (level / mix / un-level / spread-through) compute in float32:
  measured −6.8 % on the finished 14-band render (194.8 → 181.6 s on the card command) and
  −7.2 % on a 1400 px single sheet, the
  picture moves in the last bit only (worst pixel 1/255; on the big sheet 22 px above
  1/255 and 4 single-pixel dots above 5/255) and repeats stay deterministic. **Not the
  bit-exact path: the reference md5s belong to the f64 default, under f32 `copy.png` hashes
  differently** (700 px gold `0348135c…` vs f32 `b12b1435…`). What does *not* change is the
  stroke journal: `copy.jsonl` (and every band journal) stays byte-identical under f32 — the
  flag moves pixel values, never a painting decision — so undo/repair features and the
  journal gates are unaffected. Use it for drafts and previews; the golden band presets keep
  `нет` and their job environment stays byte-for-byte the old one.
* **Stroke supplier** (`Поставщик мазков`, `лист`/`вектор`) → the CLI argument
  `--поставщик вектор` of both pipelines (an argument, not an env variable). The stroke
  plan of stages 2–4 is built in batches: **the sheet and the run journal stay
  bit-identical** — re-verified twice on 21 recipes (single-sheet *and* banded, 14 band
  journals byte-identical, 138 MB). Exception, since 04.12: with the speckle guard on (the
  default) the two paths paint *different* equally valid sheets, because skipping a stroke
  moves the random-number queue; with `--кольцо 0` bit-identity holds again, and both cases
  are pinned by slow tests. Its wall effect depends on the recipe and the machine
  load: −3.9 % and −3.4 % on two days for the pooled multichunk style, −4.3 % and −0.8 % for
  a thin single-sheet style, nothing measurable on the coarse banded finish (+1.4 % / −0.9 %
  paired). Free, but not a promise. Since 03.12 the band pipeline accepts the flag too; the
  default stays `лист`, so band reference md5s cannot move on their own.
* Both draft cards (`fast_draft_2800`, `fast_draft_2800_f32`) ship with `вектор` because it
  is bit-exact; `f32` is the only card that changes pixels.
* **`fast_finish_2800_f32`** is the finished band look with the same lever: the same 10-band
  pass in float32, 115 s instead of 122 s at 2800 px, SSIM to the source identical to four
  decimals — the pixel differences are the same class as before (a few thousand of 5.9 M
  pixels, isolated stroke-edge rounding). Accepted after a crop check, but its md5 is not the
  golden band md5, so the classic cards keep the
  exact path.
* **The sheet size follows the photo.** Opening a picture sets `Sheet size` to the photo's own
  longest edge (up to 6000 px), so nothing is silently downscaled: a 6000×4496 photo paints
  at 6000 (≈8–9 min), a 3840 one at 3840 (≈4 min). The slider stays the single control — drag
  it down for a quick look, and the estimate under it moves with it. Originals are never
  modified; `data/scaled/` is only a cache of that resize.
* The time estimate next to *Sheet size* and on the preset cards uses the measured card of
  the same mode (bands vs single-sheet) and of the same levers, so `f32` cards show their
  own measured seconds; a lever the base card was not measured with is discounted by the
  measured ratio (−8 % bands / −7 % single-sheet for `f32`, −3 % for `вектор`).

## API (curl)

```
POST /sources   {"путь": "C:/.../photo.png"} | multipart file → {id, w, h, thumb}
DELETE /sources/{id}                          → drop from the list
GET  /params    slider schema + presets + environment versions
POST /preview   {"источник": 1, "rect": {"x":444,"y":268}, "параметры": {...}}
                 → PNG from cache or {статус:"queued"} + SSE · /preview?ключ= · /preview/cancel
POST /strip     seam strip · /jobs /jobs/run /jobs/{id}/cancel · GET /out/{job}/{файл}
GET  /events    SSE: per-band progress, done/failed
```

The finished sheet — `copy.png`, `copy_flat.png`, metrics, md5 and the exact command line
for reproducing it in a console — live in the queue card.

## Tests

```
..\\.venv\\Scripts\\python.exe -m pytest app          # fast API tests (render stub)
..\\.venv\\Scripts\\python.exe -m pytest app -m slow  # golden: sheet is bit-identical to the reference
```

The golden test paints with a command built by the same `схема.команда` as the queue and
checks the md5 of `copy.png` against the 700 px (`0348135c…`, `гейты.py`) and 1400 px
(`ebc9bb5a…`, `ab_tail.py`) references, and that `--кольцо 0` still reproduces the
pre-guard sheet (`5d5a6e4d…`) with both stroke suppliers. The English UI is a display
layer only: schema
keys, the command and the cache key stay Russian — that is what the golden test guards.

## Layout

```
config.py   paths and interpreters (RENDER_PY!)
схема.py    one parameter schema → sliders, presets, command line, cache key, time estimate
store.py    SQLite: sources, queue, preview cache (LRU ~2 GB)
worker.py   subprocesses: ≤4 previews in parallel, sheets strictly one at a time, SSE events;
            metrics can never kill a job (source deleted — the sheet just has no SSIM), and
            running jobs orphaned by a restart are marked failed at startup
server.py   FastAPI + static web/
web/        viewer.js — photo/A/B/result; loupe.js — the loupe window; English labels are
            a table in app.js, schema keys and CLI values stay Russian
```

Preview cache: the key = source md5 + affecting parameters + rect + engine version (git
hash + md5 of kistbox.dll). A preview is a tile of the source scaled to sheet size — an
honest cut of the future sheet in brush/scale terms (measurements and limits in
`разработка/PREVIEW.md`, kept locally).
