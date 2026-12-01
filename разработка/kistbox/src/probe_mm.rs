// probe_mm.rs — проба порядка суммирования в `@` numpy (BLAS dgemm) для малых матриц.
//
// Нужно, чтобы понять, можно ли унести `в_кс`/`из_кс` (там (n,3)@(3,12) и (n,12)@(12,3))
// целиком в Rust побитово. Варианты: слева/справа, с FMA и без, попарно, блоками 4/8.

#[no_mangle]
pub unsafe extern "C" fn mm_f64(ai: *const f64, bi: *const f64, out: *mut f64,
                                n: usize, к: usize, м: usize, режим: usize) {
    // ai — (n, к) C-порядок, bi — (к, м) C-порядок
    for i in 0..n {
        for j in 0..м {
            let a = |q: usize| *ai.add(i * к + q);
            let b = |q: usize| *bi.add(q * м + j);
            let mut s = 0.0f64;
            match режим {
                0 => { for q in 0..к { s += a(q) * b(q); } }
                1 => { for q in (0..к).rev() { s += a(q) * b(q); } }
                2 => { for q in 0..к { s = a(q).mul_add(b(q), s); } }
                3 => { for q in (0..к).rev() { s = a(q).mul_add(b(q), s); } }
                4 => {
                    // попарно слева с FMA
                    let mut ч: Vec<f64> = (0..к).map(|q| a(q) * b(q)).collect();
                    while ч.len() > 1 {
                        let mut н = Vec::new();
                        let mut q = 0;
                        while q < ч.len() - 1 { н.push(ч[q] + ч[q + 1]); q += 2; }
                        if ч.len() % 2 == 1 { н.push(ч[ч.len() - 1]); }
                        ч = н;
                    }
                    s = ч[0];
                }
                5 => {
                    // попарно слева, FMA
                    let mut ч: Vec<f64> = (0..к).map(|q| a(q) * b(q)).collect();
                    while ч.len() > 1 {
                        let mut н = Vec::new();
                        let mut q = 0;
                        while q < ч.len() - 1 { н.push(ч[q].mul_add(1.0, ч[q + 1])); q += 2; }
                        if ч.len() % 2 == 1 { н.push(ч[ч.len() - 1]); }
                        ч = н;
                    }
                    s = ч[0];
                }
                6 => {
                    // 4 аккумулятора (SIMD-подобие), потом сумма слева
                    let mut акк = [0.0f64; 4];
                    let mut q = 0;
                    while q + 4 <= к {
                        акк[0] = a(q).mul_add(b(q), акк[0]);
                        акк[1] = a(q + 1).mul_add(b(q + 1), акк[1]);
                        акк[2] = a(q + 2).mul_add(b(q + 2), акк[2]);
                        акк[3] = a(q + 3).mul_add(b(q + 3), акк[3]);
                        q += 4;
                    }
                    let mut ост = 0.0f64;
                    while q < к { ост = a(q).mul_add(b(q), ост); q += 1; }
                    s = (акк[0] + акк[1]) + (акк[2] + акк[3]);
                    s = s.mul_add(1.0, ост);
                }
                7 => {
                    // 8 аккумулятора
                    let mut акк = [0.0f64; 8];
                    let mut q = 0;
                    while q + 8 <= к {
                        for л in 0..8 { акк[л] = a(q + л).mul_add(b(q + л), акк[л]); }
                        q += 8;
                    }
                    let mut ост = 0.0f64;
                    while q < к { ост = a(q).mul_add(b(q), ост); q += 1; }
                    s = ((акк[0] + акк[1]) + (акк[2] + акк[3])) + ((акк[4] + акк[5]) + (акк[6] + акк[7]));
                    s = s.mul_add(1.0, ост);
                }
                8 => {
                    // слева, FMA, но порядок «a*b + s» через mul_add(b, a, s) — то же самое
                    for q in 0..к { s = b(q).mul_add(a(q), s); }
                }
                9 => {
                    // 2 аккумулятора
                    let mut акк = [0.0f64; 2];
                    let mut q = 0;
                    while q < к {
                        акк[0] = a(q).mul_add(b(q), акк[0]);
                        if q + 1 < к { акк[1] = a(q + 1).mul_add(b(q + 1), акк[1]); }
                        q += 2;
                    }
                    s = акк[0] + акк[1];
                }
                _ => {}
            }
            *out.add(i * м + j) = s;
        }
    }
}
