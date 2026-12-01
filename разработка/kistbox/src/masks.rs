// masks.rs — маски текучей плёнки движка (`укладка._рамка`, `_круг`, `_разлить`, `_мениск`, `_дыры`,
// `_шов`) в Rust, 1-в-1 с numpy.
//
// Это фундамент этапа 2 плана: `_ровнять` — это 13,5 с листа, и весь его счёт стоит на этих
// масках. Всё здесь булево (uint8), поэтому «побитовость» здесь буквально: те же True/False.
//
// Что важно повторить КАК ЕСТЬ:
//   * `_круг` — не «диск растянуть», а проход по строкам: расстояние до ближнего пикселя по строке
//     (два префиксных минимума) + сдвиг строк на dy и порог `int(sqrt(R²-dy²))`; радиус пиши
//     float, Ri = int(R) — граница в 1 px у `_шов` (R = 0.1·W и 1.5) именно от этого;
//   * `_разлить` — залить отрезок маски целиком (по строкам и столбцам, парами проходов, до
//     `проходов`), а не BFS: у движка это именно отрезки, и останавливается он только когда
//     счёт `уже` перестал расти (после пары осей);
//   * `_мениск` — кадр маски на `m = int(R)+1`, обложить нулями, ДВА `_круг` вокруг дополнения:
//     `~_круг(~_круг(a, R), R)` и обрез m:-m. Это «что остаётся, если встать кругом R, не задев плёнку»;
//   * `_дыры` — дыра = фон, замкнутый плёнкой со всех сторон: `фон & ~_разлить(край, фон)`, затем
//     мениск только в кадре дыр (2·(int(R)+1));
//   * `_шов` — ровно четыре круга, два разлива, мениск и дыры в том же порядке, что в движке.
//
// Сверка: `разработка/dump_masks.py` + `verify_masks.py` — 200 настоящих вызовов на живом мазке.

use std::slice;

// ---------------------------------------------------------------------------- рамка

/// Границы прямоугольника маски: (y0, y1, x0, x1) — `y1`/`x1` как стопы срезов numpy,
/// ПОЛУОТКРЫТЫЕ: могут выйти за край массива (`_рамка` не клампит стоп, срез numpy обрежет сам).
pub(crate) fn рамка_под(a: &[u8], h: usize, w: usize, поле: usize) -> Option<(usize, usize, usize, usize)> {
    let mut ys0 = usize::MAX;
    let mut ys1 = usize::MAX;
    let mut xs0 = usize::MAX;
    let mut xs1 = usize::MAX;
    for y in 0..h {
        let стр = &a[y * w..y * w + w];
        let mut есть = false;
        for x in 0..w {
            if стр[x] != 0 {
                if !есть {
                    есть = true;
                    if xs0 == usize::MAX || x < xs0 {
                        xs0 = x;
                    }
                }
                if xs1 == usize::MAX || x > xs1 {
                    xs1 = x;
                }
            }
        }
        if есть {
            if ys0 == usize::MAX || y < ys0 {
                ys0 = y;
            }
            if ys1 == usize::MAX || y > ys1 {
                ys1 = y;
            }
        }
    }
    if ys0 == usize::MAX {
        return None;
    }
    let y0 = ys0.saturating_sub(поле);
    let y1 = ys1 + 1 + поле;
    let x0 = xs0.saturating_sub(поле);
    let x1 = xs1 + 1 + поле;
    Some((y0, y1, x0, x1))
}

// ---------------------------------------------------------------------------- круг

/// `укладка._круг(a, R)` в `out` (тот же размер, вне кадра — 0). `out` уже нулевой.
pub(crate) fn круг_в(a: &[u8], h: usize, w: usize, r: f64, out: &mut [u8]) {
    let ri = r as usize;                          // int(R)
    let (y0, y1, x0, x1) = match рамка_под(a, h, w, ri) {
        Some(f) => f,
        None => return,
    };
    // стопы numpy-срезов полуоткрытые и могут выйти за край — реальный размер обрезается холстом
    let hs = (y1.min(h)) - y0;
    let ws = (x1.min(w)) - x0;
    let далеко = if ri + 1 < 255 { (ri + 1) as u8 } else { 255u8 };    let mut d = vec![0u8; hs * ws];

    if ri == 0 {
        for y in 0..hs {
            for x in 0..ws {
                d[y * ws + x] = if a[(y0 + y) * w + x0 + x] != 0 { 0 } else { 1 };
            }
        }
    } else {
        let дал = -((ws + ri + 2) as i64);
        for y in 0..hs {
            let стр = (y0 + y) * w + x0;
            // слева: расстояние до ближнего пикселя слева же
            let mut ход = дал;
            for x in 0..ws {
                let v = if a[стр + x] != 0 { x as i64 } else { дал };
                if v > ход {
                    ход = v;
                }
                let dl = x as i64 - ход;
                d[y * ws + x] = if dl >= далеко as i64 { далеко } else { dl as u8 };
            }
            // справа: numpy берёт `minimum.accumulate` по реверсу строки — минимум по суффиксу x..W-1,
            // где маска даёт x, а не маска — 2W+Ri+2. Затем обратно по ходу.
            let mut ход = (2 * ws + ri + 2) as i64;
            for x in (0..ws).rev() {
                let v = if a[стр + x] != 0 { x as i64 } else { (2 * ws + ri + 2) as i64 };
                if v < ход {
                    ход = v;
                }
                let dr = ход - x as i64;
                if dr < d[y * ws + x] as i64 {
                    d[y * ws + x] = if dr >= далеко as i64 { далеко } else { dr as u8 };
                }
            }
        }
    }

    // b: строки кадра, над/под — `далеко` (за пределы маски пиксель не считается)
    let bh = hs + 2 * ri;
    let mut b = vec![далеко; bh * ws];
    for y in 0..hs {
        b[(ri + y) * ws..(ri + y) * ws + ws].copy_from_slice(&d[y * ws..y * ws + ws]);
    }
    for dy in -(ri as i64)..=(ri as i64) {
        let th = (r * r - (dy * dy) as f64).sqrt() as i64;   // numpy: `** 0.5` → sqrt (npy_pow)
        let старт = (ri as i64 + dy) as usize;
        for y in 0..hs {
            let bстр = старт + y;
            let dстр = (y0 + y) * w + x0;
            for x in 0..ws {
                if b[bстр * ws + x] as i64 <= th {
                    out[dстр + x] = 1;
                }
            }
        }
    }
}

// ---------------------------------------------------------------------------- разлив

/// Один проход по строкам: каждый отрезок `где` внутри строки, задетый `уже`, берётся целиком.
fn разлив_строки(уже: &mut [u8], где: &[u8], h: usize, w: usize) {
    for y in 0..h {
        let о = y * w;
        let mut x = 0;
        while x < w {
            if где[о + x] != 0 {
                let нач = x;
                let mut задет = false;
                while x < w && где[о + x] != 0 {
                    if уже[о + x] != 0 {
                        задет = true;
                    }
                    x += 1;
                }
                if задет {
                    for k in нач..x {
                        уже[о + k] = 1;
                    }
                }
            } else {
                x += 1;
            }
        }
    }
}

/// То же по столбцам. Двигаемся столбцами, чтобы кэш не страдал меньше, чем в numpy.
fn разлив_столбцы(уже: &mut [u8], где: &[u8], h: usize, w: usize) {
    for x in 0..w {
        let mut y = 0;
        while y < h {
            if где[y * w + x] != 0 {
                let нач = y;
                let mut задет = false;
                while y < h && где[y * w + x] != 0 {
                    if уже[y * w + x] != 0 {
                        задет = true;
                    }
                    y += 1;
                }
                if задет {
                    for k in нач..y {
                        уже[k * w + x] = 1;
                    }
                }
            } else {
                y += 1;
            }
        }
    }
}

/// `укладка._разлить(зерно, где, проходов)` — `уже = зерно & где`, затем пары проходов.
pub(crate) fn разлить_в(зерно: &[u8], где: &[u8], h: usize, w: usize, проходов: usize, out: &mut [u8]) {
    for i in 0..h * w {
        out[i] = if зерно[i] != 0 && где[i] != 0 { 1 } else { 0 };
    }
    let mut было: usize = out.iter().filter(|&v| *v != 0).count();
    if было == 0 {
        return;
    }
    for _ in 0..проходов {
        разлив_строки(out, где, h, w);
        разлив_столбцы(out, где, h, w);
        let стало: usize = out.iter().filter(|&v| *v != 0).count();
        if стало == было {
            break;
        }
        было = стало;
    }
}

// ---------------------------------------------------------------------------- мениск

/// `укладка._мениск(плёнка, R)`: `~_круг(~_круг(обложить(плёнка[кадр], m), R), R)[m:-m]`.
pub(crate) fn мениск_в(плёнка: &[u8], h: usize, w: usize, r: f64, out: &mut [u8]) {
    let m = (r as usize) + 1;                        // int(R) + 1
    let (y0, y1, x0, x1) = match рамка_под(плёнка, h, w, m) {
        Some(f) => f,
        None => return,
    };
    let hs = (y1.min(h)) - y0;
    let ws = (x1.min(w)) - x0;
    let ph = hs + 2 * m;
    let pw = ws + 2 * m;

    let mut обложено = vec![0u8; ph * pw];
    for y in 0..hs {
        let src = (y0 + y) * w + x0;
        let dst = (m + y) * pw + m;
        обложено[dst..dst + ws].copy_from_slice(&плёнка[src..src + ws]);
    }

    let mut круг1 = vec![0u8; ph * pw];
    круг_в(&обложено, ph, pw, r, &mut круг1);
    let mut инв = vec![0u8; ph * pw];
    for i in 0..ph * pw {
        инв[i] = if круг1[i] == 0 { 1 } else { 0 };
    }
    let mut круг2 = vec![0u8; ph * pw];
    круг_в(&инв, ph, pw, r, &mut круг2);

    for y in 0..hs {
        let dst = (y0 + y) * w + x0;
        let src = (m + y) * pw + m;
        for x in 0..ws {
            out[dst + x] = if круг2[src + x] == 0 { 1 } else { 0 };
        }
    }
}

// ---------------------------------------------------------------------------- дыры

/// `укладка._дыры(плёнка, R)` в `out`; `true` — дыры есть (None у движка).
pub(crate) fn дыры_в(плёнка: &[u8], h: usize, w: usize, r: f64, out: &mut [u8]) -> bool {
    let n = h * w;
    let mut фон = vec![0u8; n];
    for i in 0..n {
        фон[i] = if плёнка[i] == 0 { 1 } else { 0 };
    }
    let mut край = vec![0u8; n];
    for x in 0..w {
        край[x] = 1;
        край[(h - 1) * w + x] = 1;
    }
    for y in 0..h {
        край[y * w] = 1;
        край[y * w + w - 1] = 1;
    }
    let mut связно = vec![0u8; n];
    разлить_в(&край, &фон, h, w, 64, &mut связно);

    let mut дыры = vec![0u8; n];
    let mut есть = false;
    for i in 0..n {
        дыры[i] = if фон[i] != 0 && связно[i] == 0 { 1 } else { 0 };
        if дыры[i] != 0 {
            есть = true;
        }
    }
    if !есть {
        return false;
    }

    let поле = 2 * ((r as usize) + 1);
    let кадр = рамка_под(&дыры, h, w, поле);
    let (y0, y1, x0, x1) = match кадр {
        Some(f) => f,
        None => return false,
    };
    let hs = (y1.min(h)) - y0;
    let ws = (x1.min(w)) - x0;
    let mut плёнка_кадр = vec![0u8; hs * ws];
    for y in 0..hs {
        let dst = y * ws;
        let src = (y0 + y) * w + x0;
        плёнка_кадр[dst..dst + ws].copy_from_slice(&плёнка[src..src + ws]);
    }
    let mut мениск = vec![0u8; hs * ws];
    мениск_в(&плёнка_кадр, hs, ws, r, &mut мениск);

    let mut осталось = false;
    for y in 0..hs {
        for x in 0..ws {
            let i = (y0 + y) * w + x0 + x;
            if дыры[i] != 0 && мениск[y * ws + x] == 0 {
                дыры[i] = 0;
            }
            if дыры[i] != 0 {
                осталось = true;
            }
            out[i] = дыры[i];
        }
    }
    осталось
}

// ---------------------------------------------------------------------------- шов

/// `укладка._шов(своя, чужая, след_св, след_ч, W)` в `out`; `true` — щель есть (None у движка).
pub(crate) fn шов_в(
    своя: &[u8],
    чужая: &[u8],
    след_св: &[u8],
    след_ч: &[u8],
    h: usize,
    w: usize,
    ширина_W: f64,     // W кисти: R = max(0.1·W, 3.5), дыры — max(0.2·W, R)
    out: &mut [u8],
) -> bool {
    let радиус = if 0.1 * ширина_W > 3.5 { 0.1 * ширина_W } else { 3.5 };
    let n = h * w;
    let mut обе = vec![0u8; n];
    for i in 0..n {
        обе[i] = if своя[i] != 0 || чужая[i] != 0 { 1 } else { 0 };
    }
    let mut ксвоя = vec![0u8; n];
    круг_в(своя, h, w, радиус + 1.0, &mut ксвоя);
    let mut кчужая = vec![0u8; n];
    круг_в(чужая, h, w, радиус + 1.0, &mut кчужая);
    let mut зона = vec![0u8; n];
    for i in 0..n {
        зона[i] = if ксвоя[i] != 0 && кчужая[i] != 0 { 1 } else { 0 };
    }

    let mut следа_св = vec![0u8; n];
    let mut следа_ч = vec![0u8; n];
    for i in 0..n {
        следа_св[i] = if след_св[i] != 0 || своя[i] != 0 { 1 } else { 0 };
        следа_ч[i] = if след_ч[i] != 0 || чужая[i] != 0 { 1 } else { 0 };
    }
    let mut всв = vec![0u8; n];
    круг_в(&следа_св, h, w, 1.5, &mut всв);
    let mut вч = vec![0u8; n];
    круг_в(&следа_ч, h, w, 1.5, &mut вч);

    let mut встреча = vec![0u8; n];
    let mut есть = false;
    for i in 0..n {
        встреча[i] = if всв[i] != 0 && вч[i] != 0 { 1 } else { 0 };
    }
    for i in 0..n {
        if встреча[i] != 0 && зона[i] != 0 {
            есть = true;
            break;
        }
    }
    if !есть {
        return false;
    }

    let mut шов = vec![0u8; n];
    разлить_в(&встреча, &зона, h, w, 64, &mut шов);

    let mut мениск = vec![0u8; n];
    мениск_в(&обе, h, w, радиус, &mut мениск);
    let mut щель = vec![0u8; n];
    for i in 0..n {
        щель[i] = if мениск[i] != 0 && обе[i] == 0 { 1 } else { 0 };
    }
    let mut щель2 = vec![0u8; n];
    разлить_в(&шов, &щель, h, w, 64, &mut щель2);
    щель = щель2;

    // дыра шва, замкнутая с двух берегов
    let mut обе_щель = vec![0u8; n];
    for i in 0..n {
        обе_щель[i] = if обе[i] != 0 || щель[i] != 0 { 1 } else { 0 };
    }
    let рдыр = if 0.2 * ширина_W > радиус { 0.2 * ширина_W } else { радиус };
    let mut дыры = vec![0u8; n];
    if дыры_в(&обе_щель, h, w, рдыр, &mut дыры) {
        let mut кчужая15 = vec![0u8; n];
        круг_в(чужая, h, w, 1.5, &mut кчужая15);
        let mut своя_щель = vec![0u8; n];
        for i in 0..n {
            своя_щель[i] = if своя[i] != 0 || щель[i] != 0 { 1 } else { 0 };
        }
        let mut ксвоя15 = vec![0u8; n];
        круг_в(&своя_щель, h, w, 1.5, &mut ксвоя15);
        let mut разлив1 = vec![0u8; n];
        разлить_в(&ксвоя15, &дыры, h, w, 64, &mut разлив1);
        let mut разлив2 = vec![0u8; n];
        разлить_в(&кчужая15, &разлив1, h, w, 64, &mut разлив2);
        for i in 0..n {
            if разлив2[i] != 0 {
                щель[i] = 1;
            }
        }
    }

    let mut есть_щель = false;
    for i in 0..n {
        out[i] = щель[i];
        if щель[i] != 0 {
            есть_щель = true;
        }
    }
    есть_щель
}

// ---------------------------------------------------------------------------- FFI

#[no_mangle]
pub unsafe extern "C" fn frame_u8(a: *const u8, h: usize, w: usize, поле: usize, out: *mut i64) -> i32 {
    let a = slice::from_raw_parts(a, h * w);
    match рамка_под(a, h, w, поле) {
        Some((y0, y1, x0, x1)) => {
            *out = y0 as i64;
            *out.add(1) = y1 as i64;
            *out.add(2) = x0 as i64;
            *out.add(3) = x1 as i64;
            1
        }
        None => 0,
    }
}

#[no_mangle]
pub unsafe extern "C" fn circle_u8(a: *const u8, h: usize, w: usize, r: f64, out: *mut u8) {
    let a = slice::from_raw_parts(a, h * w);
    let out = slice::from_raw_parts_mut(out, h * w);
    for v in out.iter_mut() {
        *v = 0;
    }
    круг_в(a, h, w, r, out);
}

#[no_mangle]
pub unsafe extern "C" fn flood_u8(seed: *const u8, where_: *const u8, h: usize, w: usize,
                                  проходов: usize, out: *mut u8) {
    let seed = slice::from_raw_parts(seed, h * w);
    let where_ = slice::from_raw_parts(where_, h * w);
    let out = slice::from_raw_parts_mut(out, h * w);
    разлить_в(seed, where_, h, w, проходов, out);
}

#[no_mangle]
pub unsafe extern "C" fn meniscus_u8(film: *const u8, h: usize, w: usize, r: f64, out: *mut u8) {
    let film = slice::from_raw_parts(film, h * w);
    let out = slice::from_raw_parts_mut(out, h * w);
    for v in out.iter_mut() {
        *v = 0;
    }
    мениск_в(film, h, w, r, out);
}

#[no_mangle]
pub unsafe extern "C" fn holes_u8(film: *const u8, h: usize, w: usize, r: f64, out: *mut u8) -> i32 {
    let film = slice::from_raw_parts(film, h * w);
    let out = slice::from_raw_parts_mut(out, h * w);
    for v in out.iter_mut() {
        *v = 0;
    }
    if дыры_в(film, h, w, r, out) { 1 } else { 0 }
}

#[no_mangle]
pub unsafe extern "C" fn seam_u8(
    своя: *const u8, чужая: *const u8, след_св: *const u8, след_ч: *const u8,
    h: usize, w: usize, ширина_W: f64, out: *mut u8,
) -> i32 {
    let своя = slice::from_raw_parts(своя, h * w);
    let чужая = slice::from_raw_parts(чужая, h * w);
    let след_св = slice::from_raw_parts(след_св, h * w);
    let след_ч = slice::from_raw_parts(след_ч, h * w);
    let out = slice::from_raw_parts_mut(out, h * w);
    for v in out.iter_mut() {
        *v = 0;
    }
    if шов_в(своя, чужая, след_св, след_ч, h, w, ширина_W, out) { 1 } else { 0 }
}
