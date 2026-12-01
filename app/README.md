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

* **First screen**: three preset cards (human name + one line of what it is + ≈time),
  three main sliders (`Brush size`, `Stroke density`, `Seam overlap (halo)`), the photo
  in the viewer, the queue. Everything else (`Sheet size`, seed, `Bands`, `Cut axis`,
  `Stages`, fast, order, ground, “Seam preview”, “Show band grid”) sits under a collapsed
  **Fine tuning**. Preset internals and a “what happens if you drag right” hint live in
  titles/labels.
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
* Presets are keys 1–3; “Add to queue” is Enter; “Seam preview” (in Fine tuning) paints a
  strip across a band border — the only way to actually see the halo effect. The queue
  header shows a total estimate (“Queue · 2 waiting · ≈1.8 min”).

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
checks the md5 of `copy.png` against the 700 px (`5d5a6e4d…`, `гейты.py`) and 1400 px
(`adbc5ff8…`, `ab_tail.py`) references. The English UI is a display layer only: schema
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
