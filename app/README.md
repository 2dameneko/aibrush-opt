# Brush (Кистью) — local oil-painting studio

Web front for the pipeline (`движок/paint_copy2.py` / `paint_bands.py`):
drop a photo → presets and sliders → **the loupe window paints what is under it** →
“⚡ Render now” for one sheet or “Add to queue” → “Run queue” for a batch. One user,
everything on `127.0.0.1`; the app never changes the engine — it only builds the command
line and runs it as a subprocess.

Code and comments follow the engine's Russian naming; the main interface is in English.

## Running

Set up the project `.venv` using the [Windows quick start](../README.md#quick-start-on-windows),
then run from the repository root:

```powershell
.\app\run.cmd
```

Opens [http://127.0.0.1:8123/](http://127.0.0.1:8123/) in the browser. Static files and API come from one
process (FastAPI + uvicorn); state lives in `app/data/app.db`.

* Renders run in a separate Python process, using the project `.venv` by default. Set
  `AIBRUSH_RENDER_PY` to override the interpreter. Keep NumPy 2.2.6 / SciPy 1.15.3 / Pillow 12.3.0
  for bit-exact golden renders. The server and renderer versions are recorded in each job's
  `окружение.txt` and shown behind ⓘ in the header.

## Screen and gestures

* **First screen**: preset cards (four classic banded looks, plus draft and f32 options),
  `Brush size`, `Stroke density`, the photo, and the queue. Sheet size, seed, band settings,
  speckle controls, stages, ground, seam preview, and the band grid are under **Fine tuning**.
  Changing the band count or halo selects a different stroke layout, not just a render speed.
* **Speckle guard** (`--кольцо`, off by default): optionally skips dark strokes on bright
  surroundings during the two detail stages. It can render faster because it paints fewer
  strokes, but it changes the painting.
* **Post-cleaning** (`--чистка`, off by default): use 0.7 to remove isolated dark specks from
  the finished sheet instead of skipping strokes. On the two tested 2800 px sheets, the
  Rust brightness median cut this stage from about 15 s to 8 s without changing either PNG.
  See the post-cleaning section of [the commit history](../the commit history).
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
  LRU cache keyed by `X-Preview-Key`. Slider changes are grouped into one repaint;
  late responses do not replace the current tile. Changing *Sheet size* loads the new
  photo scale before requesting a tile. “R” repaints manually.
* **⚡ Render now** — one sheet immediately, through the same job+worker: the button shows
  progress (“rendering… band 3/14 · ≈24 s left”, “queued behind 1”). The finished sheet
  opens in the same viewer: a **Photo / A/B / Painted** switch at top right, the dashed
  A/B line drags (photo left, painting right). Below the viewer — a result card: name ·
  md5 · time, “Save sheet” (`copy.png`) and “Save flat” (`copy_flat.png`) as download
  links, and “Open folder”. Before the first render the A/B/Painted switch is hidden —
  there is nothing to compare yet.
* Waiting: sliders and dragging stay live. A rapid slider sequence sends one preview request
  after ~700 ms; moving the loupe repaints after ~400 ms. Late responses are ignored.
* Number keys select presets; “Add to queue” is Enter; “Seam preview” (in Fine tuning) paints a
  strip across a band border — the only way to actually see the halo effect. The queue
  header shows a total estimate (“Queue · 2 waiting · ≈1.8 min”).

## Fast draft mode (brush pool + spawn workers)

**Draft/preview mode — one sheet with looser brushwork, not the finished look.** The
`fast_draft_2800` preset paints one whole sheet in a single `paint_copy2` pass with
brush copies pooled over worker processes: `--пул-кистей 8`, `--cores 8`,
`--порядок полосы`, and `KIST_SPAWN=1`. The reference time at 2800 px with the guard off
is 140 s versus 134 s for the 10-band `b085_p20` finish. Pick the draft for the single-sheet
look, not as a faster replacement for the four classic banded presets.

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
  measured −6.8% on the 14-band finish (194.8 → 181.6 s) and −7.2% on a 1400 px single
  sheet. **Not bit-exact:** PNG hashes differ, with occasional larger differences at stroke
  edges. The checked stroke journals remained byte-identical. Classic presets keep `нет`
  (the exact path).
* **Stroke supplier** (`Поставщик мазков`, `лист`/`вектор`) → the CLI argument
  `--поставщик вектор` of both pipelines (an argument, not an env variable). The stroke
  plan of stages 2–4 is built in batches: **the sheet and the run journal stay
  bit-identical** — re-verified twice on 21 recipes (single-sheet *and* banded, 14 band
  journals byte-identical, 138 MB) when the speckle guard is off (the default). Turning on
  the guard can make the suppliers produce different sheets: skipping a stroke advances
  their random-number streams differently. Both cases are pinned by slow tests. Its wall
  effect depends on the recipe and the machine
  load: −3.9 % and −3.4 % on two days for the pooled multichunk style, −4.3 % and −0.8 % for
  a thin single-sheet style, nothing measurable on the coarse banded finish (+1.4 % / −0.9 %
  paired). Free, but not a promise. Since 03.12 the band pipeline accepts the flag too; the
  default stays `лист`, so band reference md5s cannot move on their own.
* Both draft cards (`fast_draft_2800`, `fast_draft_2800_f32`) ship with `вектор` because it
  is bit-exact; `f32` is the only card that changes pixels.
* **`fast_finish_2800_f32`** is the finished band look with the same lever: the same 10-band
  pass in float32, 125 s instead of 134 s at 2800 px, SSIM to the source identical to four
  decimals — the pixel differences are the same class as before (a few thousand of 5.9 M
  pixels, isolated stroke-edge rounding). Accepted after a crop check, but its md5 is not the
  golden band md5, so the classic cards keep the
  exact path.
* **The sheet size follows the photo.** Opening a picture sets `Sheet size` to the photo's own
  longest edge (up to 6000 px). On the benchmark machine, a 6000×4496 photo took about
  9–10 min with the measured classic presets. Lower the slider for a quicker look; the
  viewer and loupe follow that scale. Originals are never modified; `data/scaled/` caches
  resized copies.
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

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install pytest httpx
.\.venv\Scripts\python.exe -m pytest app           # API, post-cleaning and UI regression tests
.\.venv\Scripts\python.exe -m pytest app -m slow   # real renders and golden hashes
```

The API tests use a render stub. The UI regression test runs if Node.js is installed,
and the native post-cleaning checks run if `kistbox` exports the median kernel. The slow
suite uses the same command builder as the queue and checks the default 700 px
(`5d5a6e4d…`) and 1400 px (`adbc5ff8…`) sheets, plus the guard, batched supplier and f32
variants. It requires the local reference image under `разработка/out/source/`; a fresh
clone without that image skips the golden renders.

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

Preview cache: the key combines the source MD5, rendering parameters, sheet scale, tile
rectangle, and engine version (Git hash and kistbox.dll MD5). The loupe paints a tile from
the source at the requested scale. It shows the selected area with the chosen brush settings,
but it is not a pixel-identical crop of the independently planned final sheet.
