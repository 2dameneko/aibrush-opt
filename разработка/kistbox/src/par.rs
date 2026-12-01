// par.rs — параллельные версии ядер (этап 8): `blur121` по строкам, `splat9` по полям K.
//
// Почему побитово:
//   * `blur121`: строки независимы (каждая пишет свою строку `b`/`c`, читает `inp` только);
//     барьер между проходами гарантирует, что `inp`/`b`/`c` видны целиком. Порядок сложений
//     внутри строки тот же, что в оригинале — ответ бит в бит.
//   * `splat9`: поля K независимы полностью (ячейка — k подряд, каждая нить пишет свой диапазон c).
//     Порядок по отсчётам i внутри каждой ячейки тот же, поэтому суммы по c побитовы.
//     Число годных отсчётов не зависит от поля — считаем его один раз до нитей.
//
// Платформенно-независимо: только `std::thread::scope` + `std::sync::Barrier`, никакого fork.

use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Barrier;

/// `blur121_f64` параллельно по строкам. Нити барьером делят проходы: сначала `b`, потом `c`,
/// затем следующий проход читает `c` как `inp`.
#[no_mangle]
pub unsafe extern "C" fn blur121_par_f64(
    a: *const f64,
    out: *mut f64,
    b: *mut f64,
    c: *mut f64,
    h: usize,
    w: usize,
    проходов: usize,
    ядра: usize,
) {
    if ядра < 2 || h < 2 || проходов == 0 {
        crate::blur121_f64(a, out, b, c, h, w, проходов);
        return;
    }
    let ядра = std::cmp::min(std::cmp::max(ядра, 1), h);

    let (а, б, с) = (a as usize, b as usize, c as usize);
    let out_addr = out as usize;
    let барьер = Barrier::new(ядра);

    std::thread::scope(|поле| {
        for н in 0..ядра {
            let барьер = &барьер;
            let старт = h * н / ядра;
            let конец = h * (н + 1) / ядра;
            поле.spawn(move || {
                let а = а as *const f64;
                let б = б as *mut f64;
                let с = с as *mut f64;
                let mut inp = а;
                for _ in 0..проходов {
                    for i in старт..конец {
                        let стр = i * w;
                        for x in 0..w {
                            *б.add(стр + x) = *inp.add(стр + x) * 0.5;
                        }
                        if i > 0 {
                            let верх = стр - w;
                            for x in 0..w {
                                *б.add(стр + x) += *inp.add(верх + x) * 0.25;
                            }
                        }
                        if i + 1 < h {
                            let низ = стр + w;
                            for x in 0..w {
                                *б.add(стр + x) += *inp.add(низ + x) * 0.25;
                            }
                        }
                    }
                    барьер.wait();
                    for i in старт..конец {
                        let стр = i * w;
                        for x in 0..w {
                            *с.add(стр + x) = *б.add(стр + x) * 0.5;
                        }
                        for x in 1..w {
                            *с.add(стр + x) += *б.add(стр + x - 1) * 0.25;
                        }
                        for x in 0..w.saturating_sub(1) {
                            *с.add(стр + x) += *б.add(стр + x + 1) * 0.25;
                        }
                    }
                    барьер.wait();
                    inp = с;
                }
            });
        }
    });

    std::ptr::copy_nonoverlapping(c, out_addr as *mut f64, h * w);
}

/// `splat9_f64` параллельно по полям K.
#[no_mangle]
pub unsafe extern "C" fn splat9_par_f64(
    xs: *const f64,
    ys: *const f64,
    n: usize,
    bw: usize,
    bh: usize,
    wei: *const f64,
    k: usize,
    out: *mut f64,
    sc: *mut f64,
    ядра: usize,
) -> usize {
    if ядра < 2 || k < 2 {
        return crate::splat9_f64(xs, ys, n, bw, bh, wei, k, out, sc);
    }
    let ядра = std::cmp::min(std::cmp::max(ядра, 1), k);

    let fw = 2 * bw;
    let fh = 2 * bh;
    let м = fw * fh;
    std::ptr::write_bytes(sc, 0, м * k);

    let fw_i = fw as isize;
    // годные отсчёты: не зависят от поля — считаем один раз, до нитей
    let mut годных = 0usize;
    {
        let xs_s = std::slice::from_raw_parts(xs, n);
        let ys_s = std::slice::from_raw_parts(ys, n);
        for i in 0..n {
            let xr = xs_s[i] * 2.0 - 0.5;
            let yr = ys_s[i] * 2.0 - 0.5;
            let rx = xr.round_ties_even();
            let ry = yr.round_ties_even();
            if rx >= 1.0 && rx < fw_i as f64 - 1.0 && ry >= 1.0 && ry < fh as f64 - 1.0 {
                годных += 1;
            }
        }
    }

    let сдвиги: [isize; 9] = [
        -fw_i - 1, -fw_i, -fw_i + 1,
        -1, 0, 1,
        fw_i - 1, fw_i, fw_i + 1,
    ];

    let (xs, ys, wei, sc) = (xs as usize, ys as usize, wei as usize, sc as usize);
    let out_addr = out as usize;

    // проход 1: по отсчётам (каждая нить — свой диапазон c)
    std::thread::scope(|поле| {
        for н in 0..ядра {
            let старт = k * н / ядра;
            let конец = k * (н + 1) / ядра;
            поле.spawn(move || {
                let xs = xs as *const f64;
                let ys = ys as *const f64;
                let wei = wei as *const f64;
                let sc = sc as *mut f64;
                for i in 0..n {
                    let xr = *xs.add(i) * 2.0 - 0.5;
                    let yr = *ys.add(i) * 2.0 - 0.5;
                    let rx = xr.round_ties_even();
                    let ry = yr.round_ties_even();
                    if !(rx >= 1.0 && rx < fw_i as f64 - 1.0 && ry >= 1.0 && ry < fh as f64 - 1.0) {
                        continue;
                    }
                    let ix = rx as isize;
                    let iy = ry as isize;
                    let fx = xr - rx;
                    let fy = yr - ry;
                    let dx0 = 0.5 - fx;
                    let dx2 = 0.5 + fx;
                    let wx = [0.5 * dx0 * dx0, 0.75 - fx * fx, 0.5 * dx2 * dx2];
                    let dy0 = 0.5 - fy;
                    let dy2 = 0.5 + fy;
                    let wy = [0.5 * dy0 * dy0, 0.75 - fy * fy, 0.5 * dy2 * dy2];
                    let база = iy * fw_i + ix;
                    let w = std::slice::from_raw_parts(wei.add(i * k), k);
                    for a in 0..3 {
                        for b_ in 0..3 {
                            let m = (база + сдвиги[3 * a + b_]) as usize;
                            let val = wy[a] * wx[b_];
                            let ячейка = std::slice::from_raw_parts_mut(sc.add(m * k), k);
                            for c in старт..конец {
                                ячейка[c] += val * w[c];
                            }
                        }
                    }
                }
            });
        }
    });

    // проход 2: восстановить поля — по полям независимо
    let размер = bw * bh;
    std::thread::scope(|поле| {
        for н in 0..ядра {
            let старт = k * н / ядра;
            let конец = k * (н + 1) / ядра;
            поле.spawn(move || {
                let sc = sc as *mut f64;
                let out = out_addr as *mut f64;
                for y in 0..bh {
                    let с00 = (2 * y) * fw + 0;
                    let с10 = (2 * y + 1) * fw;
                    for x in 0..bw {
                        let i00 = (с00 + 2 * x) * k;
                        let i01 = (с00 + 2 * x + 1) * k;
                        let i10 = (с10 + 2 * x) * k;
                        let i11 = (с10 + 2 * x + 1) * k;
                        for c in старт..конец {
                            let a = *sc.add(i00 + c);
                            let b_ = *sc.add(i01 + c);
                            let d = *sc.add(i10 + c);
                            let e = *sc.add(i11 + c);
                            *out.add(c * размер + y * bw + x) = (a + b_) + (d + e);
                        }
                    }
                }
            });
        }
    });

    // годные считаются один раз; атом не нужен
    let _ = AtomicUsize::new(0);
    годных
}

/// Счётчик `годных` считается без атома — оставлен для совместимости сигнатуры std-функции.
#[allow(dead_code)]
fn пусто(_: usize) {}
