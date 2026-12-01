// spolsh.rs — `укладка._сплошь(xs, ys, веса, X, Y, D, ii, jj)` целиком, 1-в-1 с numpy.
//
// Оригинал (укладка.py:1973):
//   пред = max(ii−1, 0); шёл = (ii > 0) & (D[пред, jj] > 0)
//   dx = шёл ? X[ii, jj] − X[пред, jj] : 0; dy — по Y так же
//   hyp = hypot(dx, dy); k = hyp > _СПЛОШЬ[0] ? ceil(hyp/_СПЛОШЬ[1]) : 1
//   если все k ≤ 1 — без изменений (ответ = вход, ядро → 0)
//   ki = int(k); кто = repeat(arange(n0), ki−1), база[q] = cumsum(ki−1) − (ki−1) по добавлениям
//   t = (q − база[q] + 1)/k[кто]
//   доля = concat([1/k, ones(len(xs)−n0)])
//   xs' = concat([xs, xs[кто] − dx[кто]·t])          — ВСЕ xs, затем добавленные
//   веса' = concat([w·доля, w[кто]/k[кто]])
//
// ВАЖНО: `ii`, `jj` — индексы СТРОКИ/СТОЛБЦА X/Y/D (могут повторяться; len(ii) — число «своих»
// отсчётов). X/Y/D — (n_str, nm). Поэтому читаем X[ii[i], jj[i]], а не плоско.
//
// Длина выхода = len(xs) + m. Буферы даёт вызывающий (ядро только заполняет).
//
// Сверка: `dump_spolsh.py` + `verify_spolsh.py`.

use std::slice;

#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub unsafe extern "C" fn spolsh_f64(
    xs: *const f64,          // (nx)
    ys: *const f64,
    веса: *const *const f64, // K указателей на входные веса (по nx)
    xs_out: *mut f64,        // (nx + m)
    ys_out: *mut f64,
    веса_out: *mut *mut f64, // K указателей на выходные веса (nx + m)
    K: usize,
    X: *const f64,           // (n_str, nm)
    Y: *const f64,
    D: *const f64,           // (n_str, nm)
    ii: *const i64,          // (n0) — индексы строки
    jj: *const i64,          // (n0) — индексы столбца
    n0: usize,               // len(ii) — «свои»
    nx: usize,               // len(xs)
    n_str: usize,            // строк в X/Y/D
    nm: usize,               // столбцов
    порог_шага: f64,         // Ч._СПЛОШЬ[0]
    шаг_деления: f64,        // Ч._СПЛОШЬ[1]
    вместимость: usize,      // место выходов: nx + сумма(ki−1); меньше — ядро не пишет, ответ −1
    out_len: *mut usize,
) -> i32 {
    let xs_s = slice::from_raw_parts(xs, nx);
    let ys_s = slice::from_raw_parts(ys, nx);
    let Xs = slice::from_raw_parts(X, n_str * nm);
    let Ys = slice::from_raw_parts(Y, n_str * nm);
    let Ds = slice::from_raw_parts(D, n_str * nm);
    let ii_s = slice::from_raw_parts(ii, n0);
    let jj_s = slice::from_raw_parts(jj, n0);

    let mut ki = vec![1i64; n0];
    let mut dx = vec![0f64; n0];
    let mut dy = vec![0f64; n0];
    for i in 0..n0 {
        let пред = if ii_s[i] > 0 { (ii_s[i] - 1) as usize } else { 0 };
        let шёл = ii_s[i] > 0 && Ds[пред * nm + jj_s[i] as usize] > 0.0;
        if шёл {
            dx[i] = Xs[ii_s[i] as usize * nm + jj_s[i] as usize]
                  - Xs[пред * nm + jj_s[i] as usize];
            dy[i] = Ys[ii_s[i] as usize * nm + jj_s[i] as usize]
                  - Ys[пред * nm + jj_s[i] as usize];
        }
        let hyp = dx[i].hypot(dy[i]);
        ki[i] = if hyp > порог_шага {
            (hyp / шаг_деления).ceil() as i64
        } else {
            1
        };
    }
    if ki.iter().all(|&v| v <= 1) {
        *out_len = nx;
        return 0;
    }

    let mut кто: Vec<usize> = Vec::new();
    let mut база: Vec<i64> = Vec::new();
    let mut нак = 0i64;
    for i in 0..n0 {
        for _ in 0..(ki[i] - 1) {
            кто.push(i);
            база.push(нак);
        }
        нак += ki[i] - 1;
    }
    let m = кто.len();
    let всего = nx + m;
    if всего > вместимость {                       // буфер мал — считать движку (ответ −1, ничего не писано)
        *out_len = всего;
        return -1;
    }
    *out_len = всего;

    let mut t = vec![0f64; m];
    for q in 0..m {
        t[q] = (q as f64 - база[q] as f64 + 1.0) / ki[кто[q]] as f64;
    }
    let mut доля = vec![0f64; nx];
    for i in 0..n0 {
        доля[i] = 1.0 / ki[i] as f64;
    }
    for i in n0..nx {
        доля[i] = 1.0;
    }

    let x_o = slice::from_raw_parts_mut(xs_out, всего);
    let y_o = slice::from_raw_parts_mut(ys_out, всего);
    for i in 0..nx {
        x_o[i] = xs_s[i];
        y_o[i] = ys_s[i];
    }
    for q in 0..m {
        let i = кто[q];
        x_o[nx + q] = xs_s[i] - dx[i] * t[q];
        y_o[nx + q] = ys_s[i] - dy[i] * t[q];
    }
    for c in 0..K {
        let w = slice::from_raw_parts(*веса.add(c), nx);
        let w_o = slice::from_raw_parts_mut(*веса_out.add(c), всего);
        for i in 0..nx {
            w_o[i] = w[i] * доля[i];
        }
        for q in 0..m {
            let i = кто[q];
            w_o[nx + q] = w[i] / ki[i] as f64;
        }
    }
    1
}
