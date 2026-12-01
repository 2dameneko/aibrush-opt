// Хвост мазка, стадия A-3a: `укладка.положить_мазок`, строки 2761–2763 — цвет по гребням.
//
// Python-оригинал (в теле мазка):
//     ц = по_гребню(цвета, i0, г, ii, jj) * f0[ii] + по_гребню(цвета, i1, г, ii, jj) * f1[ii]
//     if тон_бор is not None:
//         ц = зажать(ц * по_отсчётам(тон_бор, ii, jj), 0.0, 1.0)
//
// Где `цвета` — (Nc, nr, 3) float64, `i0/i1` — шаги переноса под шагом пути (intp, N),
// `г` — гребень отсчёта (intp, nm), `ii/jj` — отсчёты следа (intp, K), `f0/f1` — доли шагов
// ((N,1) float64 — в памяти это плоские N), `тон_бор` — тон борозд (bh, bw) или нет.
//
// Побитовость: каждый канал — это ровно `a * f0 + b * f1` над f64 (numpy тоже делает gather,
// два умножения и сложение поэлементно — тот же IEEE-порядок), тон — умножение и `clip`
// со строгой семантикой ufunc (`crate::зажать`). Выход за границы индексов — код 1, и
// обвязка считает оригиналом (`по_гребню` при `вне` тоже уходит во fancy-индексирование).

/// `ц[k, c] = цвета[i0[ii[k]], г[jj[k]], c] * f0[ii[k]] + цвета[i1[ii[k]], г[jj[k]], c] * f1[ii[k]]`,
/// затем тон и зажим. Возвращает 0; 1 — индексы вышли за поле (обвязка зовёт оригинал).
#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub unsafe extern "C" fn cvet_po_grebnyam_f64(
    цвета: *const f64, // (Nc, nr, 3) C
    i0: *const isize,  // (N)
    i1: *const isize,  // (N)
    г: *const isize,   // (nm)
    ii: *const isize,  // (K)
    jj: *const isize,  // (K)
    f0: *const f64,    // (N)
    f1: *const f64,    // (N)
    тон: *const f64,   // (bh, bw, 3) | null
    н: usize,          // длина `i0/i1/f0/f1`
    нc: usize,
    nr: usize,
    нм: usize,
    к: usize,
    out: *mut f64,     // (K, 3)
) -> i32 {
    for k in 0..к {
        let ii_k = *ii.add(k) as usize;
        let jj_k = *jj.add(k) as usize;
        if ii_k >= н {
            return 1;
        }
        let i0_k = *i0.add(ii_k) as usize;
        let i1_k = *i1.add(ii_k) as usize;
        if jj_k >= нм || i0_k >= нc || i1_k >= нc {
            return 1;
        }
        let gj = *г.add(jj_k) as usize;
        if gj >= nr {
            return 1;
        }
        let ф0 = *f0.add(ii_k);
        let ф1 = *f1.add(ii_k);
        let a = цвета.add((i0_k * nr + gj) * 3);
        let b = цвета.add((i1_k * nr + gj) * 3);
        let d = out.add(k * 3);
        if тон.is_null() {
            for c in 0..3 {
                *d.add(c) = *a.add(c) * ф0 + *b.add(c) * ф1;
            }
        } else {
            let т = тон.add((ii_k * нм + jj_k) * 3); // поле (bh, bw, 3): bw == nm == длина `г`
            for c in 0..3 {
                *d.add(c) = crate::зажать((*a.add(c) * ф0 + *b.add(c) * ф1) * *т.add(c), 0.0, 1.0);
            }
        }
    }
    0
}
