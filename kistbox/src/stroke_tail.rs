// stroke_tail.rs — хвост мазка (`укладка.py:2669–2859`), этап 7 (`PLAN_STROKE_RUN` §4).
//
// Перенесена первая, самая изолированная стадия — `_валик_бока` (укладка.py:1676–1730):
// валик по бокам следа. Случайных чисел не потребляет, состояние кисти не трогает, только
// множит и дописывает `D` на месте. `stroke_tail_f64` — каркас кадра всего хвоста: он считает
// пригодность (редкие ветки → отказ); стадии, ещё не перенесённые, оставляют мазок на Python.
//
// Ловушки побитовости (разобраны на предыдущих ядрах, см. PLAN_RUST §8):
// * суммы по непрерывной оси (`D.sum(axis=1)`, `(Вых/Hг).mean(axis=1)`, `вес.sum(axis=1)`,
//   `лёг[...].sum()`) — pairwise `parная_сумма`, НЕ обычный цикл;
// * `неровн[:, гр].mean()` — редукция ПО СТРИДАМ, numpy складывает подряд по индексу;
// * `np.convolve` — порядок окон `_pyarray_correlate` numpy 2.2 (проверено пробой побитово):
//   рост Σ a[j]·v[i−j]; середина — окна по n2 = min(na,nv); окна ≤ 15 считает `small_correlate`
//   (тот же порядок, что последовательный), окна ≥ 16 — CBLAS `ddot` (OpenBLAS 0.3.29 Haswell),
//   его порядок воспроизводит `dot_blas` ниже (`BLAS_порядок.md` §2, 1056/1056 на снятых окнах);
//   хвост — падающее окно; 'same' = окно [(nv−1)/2 .. +na] ПОСЛЕ swap, при swap выход развёрнут;
// * `np.argmax(bool-строки)` — если True нет, возвращает 0 (не первый индекс среза);
// * `np.hanning` = 0.5 + 0.5·cos(π·(1−M+2k)/(M−1)) — та же либм-`cos`, что у numpy (проба);
// * `** 1.5` и `(100/W)**0.5` — npy_pow: особые случаи и `pow` из Си-рантайма (probe_pow);
// * `зажать`/np.maximum — семантика ufunc (NaN насквозь, −0.0 остаётся);
// * `np.add.at` — накопление в порядке обхода индексов (строка за строкой, бока по очереди);
// * билинейные переносы (`запас[i0]·f0 + запас[i1]·f1`) — без FMA.

use crate::{зажать, parная_сумма, максимум, минимум};

extern "C" {
    fn pow(x: f64, y: f64) -> f64;
    fn exp(x: f64) -> f64;
    fn cos(x: f64) -> f64;
    fn hypot(x: f64, y: f64) -> f64;
}

const PI: f64 = core::f64::consts::PI;

/// `a ** b` как `npy_pow`: особые случаи целых/половинных показателей, иначе Си-рантаймный `pow`.
#[inline]
fn степень(x: f64, b: f64) -> f64 {
    if b == 0.0 {
        1.0
    } else if b == 0.5 {
        x.sqrt()
    } else if b == -0.5 {
        1.0 / x.sqrt()
    } else if b == 1.0 {
        x
    } else if b == 2.0 {
        x * x
    } else if b == -1.0 {
        1.0 / x
    } else {
        unsafe { pow(x, b) }
    }
}

/// `np.hanning(m)` побитово: `w[k] = 0.5 + 0.5*cos(pi*n/(M-1))`, `n = 1 - M + 2k`
/// (numpy 2.x собирает аргумент умножением ДО деления; проверено сверкой модели с numpy).
fn ханнинг(m: usize) -> Vec<f64> {
    let mf = m as f64;
    (0..m)
        .map(|k| {
            let n = 1.0 - mf + 2.0 * (k as f64);
            0.5 + 0.5 * unsafe { cos(PI * n / (mf - 1.0)) }
        })
        .collect()
}

/// Одно окно `np.convolve`, т.е. CBLAS `ddot` (OpenBLAS 0.3.29 Haswell, `BLAS_порядок.md` §2):
/// блоки по 16 элементов, 16 независимых цепочек `acc[4][4]` через `mul_add` (одиночное
/// округление = `vfmadd231pd`), вертикальная свёртка `T[k][l] = acc[k][l] + acc[k][l+2]`,
/// дерево `(T0+T1)+(T2+T3)`, hadd `W[0]+W[1]`; хвост `i = 16m..n−1` — обычный mul+add
/// БЕЗ FMA (два округления: GCC в сборке OpenBLAS mul+add не склеил, проверено эмпирически).
/// При n ≤ 15 (`m = 0`) ddot идёт в свою скалярную ветку `n1 = 0` — подряд mul+add, побитово
/// равен последовательному циклу и `small_correlate` (`probe_small_n.py`), поэтому этой функции
/// достаточно и для малых окон. Табу: не заменять блоки на `.sum()`/итератор-редукции —
/// LLVM без fast-math не переассоциирует, но редукция portable_simd/.sum() порядок меняет.
#[inline]
fn dot_blas(x: &[f64], y: &[f64]) -> f64 {
    debug_assert_eq!(x.len(), y.len());
    let n = x.len();
    let m = n / 16;
    let mut acc = [[0.0f64; 4]; 4];
    for b in 0..m {
        let base = 16 * b;
        for k in 0..4 {
            for j in 0..4 {
                let i = base + 4 * k + j;
                acc[k][j] = x[i].mul_add(y[i], acc[k][j]);
            }
        }
    }
    let mut d = if m == 0 {
        0.0
    } else {
        let т = |k: usize| [acc[k][0] + acc[k][2], acc[k][1] + acc[k][3]];
        let (u0, u1) = {
            let (t0, t1) = (т(0), т(1));
            (t0[0] + t1[0], t0[1] + t1[1])
        };
        let (v0, v1) = {
            let (t2, t3) = (т(2), т(3));
            (t2[0] + t3[0], t2[1] + t3[1])
        };
        let w0 = u0 + v0;
        let w1 = u1 + v1;
        w0 + w1
    };
    for i in 16 * m..n {
        let произв = y[i] * x[i]; // хвост: mul и add ОТДЕЛЬНО, в FMA не склеивать
        d = d + произв;
    }
    d
}

/// `np.convolve(a, v, mode)` для float64 в порядке окон `_pyarray_correlate`; каждое окно
/// считает `dot_blas` — побитово на всех длинах (эмуляция с этой моделью окна против numpy:
/// 1056/1056 на снятых вызовах, `probe_blas_order.py`). Результат numpy — всегда истинная
/// свёртка F (она коммутативна, порядок a/v не важен); 'same' — центральное окно
/// `F[(nmin−1)/2 .. +nmax]` (длина max, не min!). Разворота нет.
/// None — пустой вход (окна > 15 больше не отказ: их считает `dot_blas`).
fn свёртка(a: &[f64], v: &[f64], same: bool) -> Option<Vec<f64>> {
    if a.is_empty() || v.is_empty() {
        return None;
    }
    let (a, v) = if a.len() < v.len() { (v, a) } else { (a, v) };
    let (n1, n2) = (a.len(), v.len());
    // vf = v[::-1] — numpy материализует развёрнутое ядро (`NPY_ARRAY_DEFAULT`), окна — его
    // непрерывные подсрезы; раскладка par по позициям совпадает с `_pyarray_correlate`
    let vf: Vec<f64> = v.iter().rev().copied().collect();
    let mut out = vec![0.0; n1 + n2 - 1];
    for i in 0..n2 - 1 {
        // рост: Σ_{j≤i} a[j]·v[i−j] = dot(a[0..i+1], vf[n2−1−i ..])
        out[i] = dot_blas(&a[..i + 1], &vf[n2 - 1 - i..]);
    }
    for i in 0..=n1 - n2 {
        // середина: полные окна по n2 против развёрнутого ядра
        out[n2 - 1 + i] = dot_blas(&a[i..i + n2], &vf);
    }
    let mut m = n2 - 1;
    for i in 0..n2 - 1 {
        // хвост: падающее окно a[p1..p1+m] против vf[..m]
        let p = (n1 - n2 + 1) + i;
        out[n2 - 1 + (n1 - n2 + 1) + i] = dot_blas(&a[p..p + m], &vf[..m]);
        m -= 1;
    }
    if same {
        out = out[(n2 - 1) / 2..(n2 - 1) / 2 + n1].to_vec();
    }
    Some(out)
}

/// `_острая` (укладка.py:933) — `острая` в обвязке считается здесь же, теми же операциями;
/// `о` = `Ч._ОСТРАЯ`.
#[inline]
fn острая(w: f64, остр: f64, о: [f64; 2]) -> f64 {
    зажать((о[0] - w) / о[1], 0.0, 1.0) * остр
}

/// `_валик_бока` (укладка.py:1676–1730) на месте. Возвращает 0 — применено (или вернул D как
/// есть), 1 — отказ (редкая ветка), вызывающий делает Python-оригиналом.
///
/// `в` — 11 чисел `Ч._ВАЛИК`, `о` — `Ч._ОСТРАЯ`, `форма_плоская` — `к.форма == 'плоская'`,
/// `нет` — мягкая/чистая/скупо/сухая/мутная (валик не работает). `сила` считается здесь же
/// формулой движка — обвязке не нужно ничего дублировать.
#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub unsafe extern "C" fn tail_valik_f64(
    d: *mut f64,                    // (n, nm) — краска по выборкам профиля, меняется НА МЕСТЕ
    n: usize, nm: usize,
    p: *const f64,                  // (n,) нажим по пути
    rasp: *const f64,               // (n,) распор ворса
    vyx: *const f64,                // (nc, nr) толщина укладки по шагам
    nerovn: *const f64,             // (nc, nr) неровный запас
    hg: *const f64,                 // (nr,) плёнка гребней
    nc: usize, nr: usize,
    i0: *const i64, i1: *const i64, // (n,) шаги переноса
    f0: *const f64, f1: *const f64, // (n,) доли шагов (f0[:, 0], f1[:, 0])
    ds: f64, w: f64, gusto: f64,
    net: u8,                        // `нет`
    forma_ploskaya: u8,             // `к.форма == 'плоская'`
    остriyo: f64,                   // `к.остриё`
    v: *const f64,                  // Ч._ВАЛИК (11)
    o: *const f64,                  // Ч._ОСТРАЯ (2)
) -> i32 {
    let в = std::slice::from_raw_parts(v, 11);
    let о = [*o, *o.add(1)];
    // ── сила (укладка:1686) и ранние выходы ───────────────────────────────────────────
    let сила = if net != 0 || forma_ploskaya == 0 {
        0.0
    } else {
        gusto * (1.0 - острая(w, остriyo, о)) * в[0] * зажать(степень(100.0 / w, 0.5), 1.0, 1.12)
    };
    if в[10] != 0.0 {
        return 1; // `_замкнуть` (окно_кр) ещё не перенесён — редкая ветка, делает Python
    }
    if !(сила > 0.0) || nm < 8 || nr < 3 || n == 0 {
        return 0; // как `if сила <= 0 or с.nm < 8 or с.nr < 3: return D`
    }
    // ядро hanning: nk = max(round(В[3]·W/ds), 1); окна любой длины считает `dot_blas`
    let nk = (((в[3] * w) / ds).round_ties_even() as i64).max(1) as usize;
    let d = std::slice::from_raw_parts_mut(d, n * nm);
    let p = std::slice::from_raw_parts(p, n);
    let rasp = std::slice::from_raw_parts(rasp, n);
    let вых = std::slice::from_raw_parts(vyx, nc * nr);
    let неровн = std::slice::from_raw_parts(nerovn, nc * nr);
    let hг = std::slice::from_raw_parts(hg, nr);
    let i0 = std::slice::from_raw_parts(i0, n);
    let i1 = std::slice::from_raw_parts(i1, n);
    let f0 = std::slice::from_raw_parts(f0, n);
    let f1 = std::slice::from_raw_parts(f1, n);

    // ── полна: с какой каплей гребень ещё кладёт; жмёт: нажим выше порога, перенесённый ─
    let mut полна = vec![0.0; nc];
    let mut рядок = vec![0.0; nr];
    for c in 0..nc {
        for j in 0..nr {
            рядок[j] = вых[c * nr + j] / hг[j];
        }
        полна[c] = зажать((parная_сумма(&рядок) / (nr as f64) - в[8]) / в[9], 0.0, 1.0);
    }
    let mut жмёт = vec![0.0; n];
    for i in 0..n {
        let т = зажать((p[i] - в[1]) / в[2], 0.0, 1.2);
        жмёт[i] = т * (полна[i0[i] as usize] * f0[i] + полна[i1[i] as usize] * f1[i]);
    }
    // ряд: сколько краски легло в ряд; жив: ряд, где валик есть
    let mut ряд = vec![0.0; n];
    let mut nnz = vec![0u32; n];
    for i in 0..n {
        let строка = &d[i * nm..i * nm + nm];
        let mut с = 0u32;
        for &x in строка {
            if x != 0.0 {
                с += 1;
            }
        }
        nnz[i] = с;
        ряд[i] = parная_сумма(строка);
    }
    let жив: Vec<bool> = (0..n).map(|i| ряд[i] > 0.0 && жмёт[i] > 0.0).collect();
    let ж: Vec<usize> = (0..n).filter(|&i| жив[i]).collect();
    if ж.is_empty() {
        return 0; // как `if not жив.any(): return D`
    }
    // кромка следа: крайняя выборка своего бока, где краски не меньше четверти средней по ряду
    let порог: Vec<f64> = (0..n)
        .map(|i| (0.25 * ряд[i]) / максимум(nnz[i] as f64, 1.0))
        .collect();
    let m = nm / 2;
    let mut кромка0 = vec![0usize; n];
    let mut кромка1 = vec![0usize; n];
    for i in 0..n {
        let строка = &d[i * nm..i * nm + nm];
        let mut а = 0usize; // np.argmax(D[:, :m] > порог) — нет True → 0
        while а < m && !(строка[а] > порог[i]) {
            а += 1;
        }
        кромка0[i] = if а < m { а } else { 0 };
        let mut t = 0usize; // np.argmax(D[:, nm-1 ..:-1] > порог) — нет True → 0
        while t < m && !(строка[nm - 1 - t] > порог[i]) {
            t += 1;
        }
        кромка1[i] = nm - 1 - if t < m { t } else { 0 };
    }
    let шаг: Vec<f64> = (0..n).map(|i| (w / (nm as f64)) * rasp[i]).collect();
    // ядро памяти гребня: hanning(nk+2)[1:-1], нормированная сумма (делением)
    let h = ханнинг(nk + 2);
    let mut ядро = h[1..nk + 1].to_vec();
    let sя = parная_сумма(&ядро);
    for x in ядро.iter_mut() {
        *x /= sя;
    }
    let место = максимум(в[5] * w, 1.0);
    let круто = максимум(в[6] * w, 0.6);
    let ширь = максимум(в[7] * w, 1.0);
    // окна колонки гребня: np.arange(-1, min(ceil((место+3·ширь)/(0.5·W/nm)) + 2, nm))
    let кш = (((((место + 3.0 * ширь) / ((0.5 * w) / (nm as f64))).ceil() as i64) + 2).min(nm as i64)) as usize;
    let k = кш + 1; // колонок; смещение ки = −1..кш−1
    let живф: Vec<f64> = жив.iter().map(|&b| if b { 1.0 } else { 0.0 }).collect();

    let mut доля = vec![0.0; n];
    let mut гребни: Vec<(Vec<usize>, Vec<f64>)> = Vec::new();
    for (бок, гр) in [(0usize, 0usize), (1usize, nr - 1)] {
        // доля бока — по запасу его крайней пряди; среднее столбца (по СТРИДАМ) numpy тоже
        // считает pairwise (`np.add.reduce` по оси — сверено пробой), не подряд
        let кол: Vec<f64> = (0..nc).map(|c| неровн[c * nr + гр]).collect();
        let дел = максимум(parная_сумма(&кол) / (nc as f64), 1e-6);
        let mut sig1 = vec![0.0; n];
        let mut sig2 = vec![0.0; n];
        for i in 0..n {
            let з = неровн[i0[i] as usize * nr + гр] / дел * f0[i]
                + неровн[i1[i] as usize * nr + гр] / дел * f1[i];
            let з = степень(зажать(з, 0.0, 2.0), в[4]);
            let часть = ((0.5 * сила) * жмёт[i]) * з * живф[i];
            доля[i] += часть;
            sig1[i] = часть * ряд[i];
            sig2[i] = if бок == 0 { кромка0[i] as f64 } else { кромка1[i] as f64 };
            sig2[i] *= живф[i];
        }
        // выдавленное ложится позади, на длине памяти гребня
        let full1 = match свёртка(&sig1, &ядро, false) {
            Some(x) => x,
            None => return 1,
        };
        let за_концом = parная_сумма(&full1[n..]);
        let t = ж.len().min(nk);
        let mut лёг: Vec<f64> = ж.iter().map(|&i| full1[i]).collect();
        for r in лёг.len() - t..лёг.len() {
            лёг[r] += за_концом / (t as f64);
        }
        // кромка сглаживается по памяти гребня (взвешенное среднее живых рядов)
        let same1 = match свёртка(&sig2, &ядро, true) {
            Some(x) => x,
            None => return 1,
        };
        let same2 = match свёртка(&живф, &ядро, true) {
            Some(x) => x,
            None => return 1,
        };
        // гребень по бокам: крутой склон наружу, пологий к телу
        let mut jj: Vec<usize> = vec![0; ж.len() * k];
        let mut гре = vec![0.0; ж.len() * k];
        for (r, &i) in ж.iter().enumerate() {
            let кр = same1[i] / максимум(same2[i], 1e-9);
            let база = if бок == 0 { кр.floor() } else { кр.ceil() };
            let порогк = -место - 0.5 * шаг[i];
            let mut sв = 0.0;
            let mut строка = vec![0.0; k];
            for c in 0..k {
                let ки = c as i64 - 1;
                let jf = if бок == 0 { база + ки as f64 } else { база - ки as f64 };
                let годен = jf >= 0.0 && jf < (nm as f64);
                let j = if годен { jf as usize } else { 0 };
                let dd = (if бок == 0 {
                    (jf as f64) - кр
                } else {
                    кр - (jf as f64)
                }) * шаг[i]
                    - место;
                let e = if dd < 0.0 {
                    -((dd / круто) * (dd / круто))
                } else {
                    -((dd / ширь) * (dd / ширь))
                };
                let вес = exp(e)
                    * (if dd > порогк && d[i * nm + j] > 0.0 { 1.0 } else { 0.0 })
                    * (if годен { 1.0 } else { 0.0 });
                строка[c] = вес;
                jj[r * k + c] = j;
                sв += вес; // ниже pairwise
            }
            let sв = parная_сумма(&строка);
            let ф = лёг[r] / максимум(sв, 1e-9);
            for c in 0..k {
                гре[r * k + c] = строка[c] * ф;
            }
        }
        гребни.push((jj, гре));
    }
    // сколько легло в гребни — столько не легло под ворсом; затем гребни ложатся на место
    for i in 0..n {
        let f = 1.0 - минимум(доля[i], 0.5);
        for j in 0..nm {
            d[i * nm + j] *= f;
        }
    }
    for (jj, гре) in &гребни {
        let mut off = 0usize;
        for &i in &ж {
            for c in 0..k {
                d[i * nm + jj[off]] += гре[off]; // np.add.at: порядок обхода индексов
                off += 1;
            }
        }
    }
    0
}

/// Отладка: те же вычисления, что `tail_valik_f64`, но промежуточные величины пишутся в
/// буферы — для сверки с Python-эталоном (`probe_вал_стадии.py`). Возвращает 0.
#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub unsafe extern "C" fn dbg_tail_valik_f64(
    d: *const f64, n: usize, nm: usize,
    p: *const f64, rasp: *const f64, vyx: *const f64, nerovn: *const f64, hg: *const f64,
    nc: usize, nr: usize,
    i0: *const i64, i1: *const i64, f0: *const f64, f1: *const f64,
    ds: f64, w: f64, sila: f64,
    v: *const f64, o: *const f64,
    жмёт: *mut f64, полна: *mut f64, row: *mut f64, кром: *mut f64,
    ядро: *mut f64, nkout: *mut i64,
    доля: *mut f64, лёг: *mut f64, крс: *mut f64, вес: *mut f64,
) -> i32 {
    let в = std::slice::from_raw_parts(v, 11);
    let d0 = std::slice::from_raw_parts(d, n * nm);
    let p = std::slice::from_raw_parts(p, n);
    let rasp = std::slice::from_raw_parts(rasp, n);
    let вых = std::slice::from_raw_parts(vyx, nc * nr);
    let неровн = std::slice::from_raw_parts(nerovn, nc * nr);
    let hг = std::slice::from_raw_parts(hg, nr);
    let i0 = std::slice::from_raw_parts(i0, n);
    let i1 = std::slice::from_raw_parts(i1, n);
    let f0 = std::slice::from_raw_parts(f0, n);
    let f1 = std::slice::from_raw_parts(f1, n);
    let mut полна_v = vec![0.0; nc];
    let mut рядок = vec![0.0; nr];
    for c in 0..nc {
        for j in 0..nr {
            рядок[j] = вых[c * nr + j] / hг[j];
        }
        полна_v[c] = зажать((parная_сумма(&рядок) / (nr as f64) - в[8]) / в[9], 0.0, 1.0);
    }
    std::ptr::copy_nonoverlapping(полна_v.as_ptr(), полна, nc);
    let mut жмёт_v = vec![0.0; n];
    for i in 0..n {
        let т = зажать((p[i] - в[1]) / в[2], 0.0, 1.2);
        жмёт_v[i] = т * (полна_v[i0[i] as usize] * f0[i] + полна_v[i1[i] as usize] * f1[i]);
    }
    std::ptr::copy_nonoverlapping(жмёт_v.as_ptr(), жмёт, n);
    let mut ряд = vec![0.0; n];
    let mut nnz = vec![0u32; n];
    for i in 0..n {
        let строка = &d0[i * nm..i * nm + nm];
        nnz[i] = строка.iter().filter(|&&x| x != 0.0).count() as u32;
        ряд[i] = parная_сумма(строка);
    }
    std::ptr::copy_nonoverlapping(ряд.as_ptr(), row, n);
    let жив: Vec<bool> = (0..n).map(|i| ряд[i] > 0.0 && жмёт_v[i] > 0.0).collect();
    let порог: Vec<f64> = (0..n)
        .map(|i| (0.25 * ряд[i]) / максимум(nnz[i] as f64, 1.0))
        .collect();
    let m = nm / 2;
    for i in 0..n {
        let строка = &d0[i * nm..i * nm + nm];
        let mut а = 0usize;
        while а < m && !(строка[а] > порог[i]) {
            а += 1;
        }
        *кром.add(2 * i) = if а < m { а } else { 0 } as f64;
        let mut t = 0usize;
        while t < m && !(строка[nm - 1 - t] > порог[i]) {
            t += 1;
        }
        *кром.add(2 * i + 1) = (nm - 1 - if t < m { t } else { 0 }) as f64;
    }
    let nk = (((в[3] * w) / ds).round_ties_even() as i64).max(1) as usize;
    *nkout = nk as i64;
    let h = ханнинг(nk + 2);
    let mut я = h[1..nk + 1].to_vec();
    let sя = parная_сумма(&я);
    for x in я.iter_mut() {
        *x /= sя;
    }
    std::ptr::copy_nonoverlapping(я.as_ptr(), ядро, nk);
    let шаг: Vec<f64> = (0..n).map(|i| (w / (nm as f64)) * rasp[i]).collect();
    let место = максимум(в[5] * w, 1.0);
    let круто = максимум(в[6] * w, 0.6);
    let ширь = максимум(в[7] * w, 1.0);
    let кш = (((((место + 3.0 * ширь) / ((0.5 * w) / (nm as f64))).ceil() as i64) + 2)
        .min(nm as i64)) as usize;
    let k = кш + 1;
    let живф: Vec<f64> = жив.iter().map(|&b| if b { 1.0 } else { 0.0 }).collect();
    let ж: Vec<usize> = (0..n).filter(|&i| жив[i]).collect();
    let mut доля_v = vec![0.0; n];
    for (бок, гр) in [(0usize, 0usize), (1usize, nr - 1)] {
        let кол: Vec<f64> = (0..nc).map(|c| неровн[c * nr + гр]).collect();
        let дел = максимум(parная_сумма(&кол) / (nc as f64), 1e-6);
        let mut sig1 = vec![0.0; n];
        let mut sig2 = vec![0.0; n];
        for i in 0..n {
            let з = неровн[i0[i] as usize * nr + гр] / дел * f0[i]
                + неровн[i1[i] as usize * nr + гр] / дел * f1[i];
            let з = степень(зажать(з, 0.0, 2.0), в[4]);
            let часть = ((0.5 * sila) * жмёт_v[i]) * з * живф[i];
            доля_v[i] += часть;
            sig1[i] = часть * ряд[i];
            sig2[i] = (if бок == 0 {
                *кром.add(2 * i) as usize
            } else {
                *кром.add(2 * i + 1) as usize
            }) as f64;
            sig2[i] *= живф[i];
        }
        let full1 = свёртка(&sig1, &я, false).unwrap_or_default();
        if бок == 1 {
            for (q, &x) in full1.iter().enumerate().take(200) {
                *вес.add(2 * n * 128 + q) = x;
            }
            for (q, &x) in sig1.iter().enumerate().take(200) {
                *вес.add(2 * n * 128 + 256 + q) = x;
            }
        }
        let t = ж.len().min(nk);
        let mut лёг_v: Vec<f64> = ж.iter().map(|&i| *full1.get(i).unwrap_or(&0.0)).collect();
        let за = parная_сумма(&full1[n..]);
        for r in лёг_v.len() - t..лёг_v.len() {
            лёг_v[r] += за / (t as f64);
        }
        let same1 = свёртка(&sig2, &я, true).unwrap_or_default();
        let same2 = свёртка(&живф, &я, true).unwrap_or_default();
        for (r, &i) in ж.iter().enumerate() {
            *лёг.add(бок * n + r) = лёг_v[r];
            let кр = same1[i] / максимум(same2[i], 1e-9);
            *крс.add(бок * n + r) = кр;
            let база = if бок == 0 { кр.floor() } else { кр.ceil() };
            let порогк = -место - 0.5 * шаг[i];
            for c in 0..k {
                let ки = c as i64 - 1;
                let jf = if бок == 0 { база + ки as f64 } else { база - ки as f64 };
                let годен = jf >= 0.0 && jf < (nm as f64);
                let j = if годен { jf as usize } else { 0 };
                let dd = (if бок == 0 { (jf as f64) - кр } else { кр - (jf as f64) }) * шаг[i]
                    - место;
                let e = if dd < 0.0 {
                    -((dd / круто) * (dd / круто))
                } else {
                    -((dd / ширь) * (dd / ширь))
                };
                let веск = exp(e)
                    * (if dd > порогк && d0[i * nm + j] > 0.0 { 1.0 } else { 0.0 })
                    * (if годен { 1.0 } else { 0.0 });
                *вес.add((бок * n + r) * 128 + c) = веск;
            }
        }
    }
    std::ptr::copy_nonoverlapping(доля_v.as_ptr(), доля, n);
    0
}

// ─────────────────────────────── `_зона_кома` / `_осел` (укладка:1751–1964, п. 21) ───────────────────────────────
//
// Стадии «сырой краски» хвоста (карта `PLAN_STROKE_RUN` §2, строка L): зона кома у конца
// хода и оседание его валом по прядям. Случайных чисел нет, состояние кисти не трогают.
// Побитовость (сверено с numpy на снятых вызовах, `verify_stroke_tail.py`):
// * `D.sum(axis=1)`, `Xл.mean(axis=1)` — pairwise по непрерывной оси (`parная_сумма`);
// * `np.median` — точный порядковый статистика: сортировка + центр (нечёт) или (a+b)/2 (чёт);
// * `np.sort`, `np.cumsum` — сортировка по total-порядку, накопление подряд;
// * `np.searchsorted(c, t)` — нижняя граница (первый `c[i] >= t`);
// * `np.bincount(..., weights=)` — накопление в порядке индексов входа (без атомарных);
// * `np.hypot` == CRT `hypot` (проба `out/probe_hypot.py`: 0 расхождений на диапазонах листа);
// * `np.rint` — банковское округление (`round_ties_even`); `int()` — усечение к нулю;
// * `_соседи` — точный порядок: сначала строки ((z[i−1]+z[i])+z[i+1]), затем колонки;
// * `_среднее` — накопленные суммы подряд по оси 0, потом по оси 1, деление ОДНО в конце;
// * `зажать(a, 0, None)` — ufunc clip: NaN насквозь; `np.minimum/maximum` — NaN распространяют;
// * `1.25 * Ч._КОМ[5] * W` — группируется как ((1.25·К5)·W), не 1.25·(К5·W) — разное округление.

/// `укладка._соседи` побитово: сумма по 3×3 за краем ноль, порядок — сначала вертикали
/// `v(j) = (z(i−1,j) + z(i,j)) + z(i+1,j)`, затем горизонтали `(v(j−1) + v(j)) + v(j+1)`.
/// `с` — число каналов на последней оси (они считаются раздельно, порядок тот же).
fn соседи(a: &[f64], h: usize, w: usize, с: usize) -> Vec<f64> {
    let mut out = vec![0.0; h * w * с];
    for k in 0..с {
        let z = |i: i64, j: i64| -> f64 {
            if i >= 0 && (i as usize) < h && j >= 0 && (j as usize) < w {
                a[((i as usize) * w + (j as usize)) * с + k]
            } else {
                0.0
            }
        };
        for i in 0..h {
            for j in 0..w {
                let в = |jj: i64| -> f64 {
                    (z(i as i64 - 1, jj) + z(i as i64, jj)) + z(i as i64 + 1, jj)
                };
                out[(i * w + j) * с + k] = (в(j as i64 - 1) + в(j as i64)) + в(j as i64 + 1);
            }
        }
    }
    out
}

/// `укладка._среднее` побитово: сумма по квадрату (2R+1)² накопленными суммами —
/// сначала вдоль оси 0 (подряд по колонке), затем оси 1, деление на (2R+1)² ОДНО в конце.
/// `a` — (h, w) плоская. За краем — ноль (срезы с зажимом границ).
fn среднее(a: &[f64], h: usize, w: usize, r: usize) -> Vec<f64> {
    // вертикальная накопленная сумма: c[i+1][j] = c[i][j] + a[i][j] (подряд сверху вниз)
    let mut c = vec![0.0f64; (h + 1) * w];
    for i in 0..h {
        for j in 0..w {
            c[(i + 1) * w + j] = c[i * w + j] + a[i * w + j];
        }
    }
    let mut в = vec![0.0f64; h * w];
    for i in 0..h {
        let вв = (i + r + 1).min(h);
        let нн = i.saturating_sub(r);
        for j in 0..w {
            в[i * w + j] = c[вв * w + j] - c[нн * w + j];
        }
    }
    // горизонтальная накопленная сумма по строкам, затем разность и ОДНО деление
    let mut out = vec![0.0f64; h * w];
    let к = ((2 * r + 1) * (2 * r + 1)) as f64; // (2R+1)**2 — целое, точное
    for i in 0..h {
        let mut с = 0.0f64;
        let сс = &mut c[..w + 1]; // буфер строки переиспользуем
        сс[0] = 0.0;
        for j in 0..w {
            с = с + в[i * w + j];
            сс[j + 1] = с;
        }
        for j in 0..w {
            let вв = (j + r + 1).min(w);
            let нн = j.saturating_sub(r);
            out[i * w + j] = (сс[вв] - сс[нн]) / к;
        }
    }
    out
}

/// `np.median` побитово: точный порядковый статистика (сортировка по total-порядку),
/// чётное число — среднее двух средних `(a + b) / 2` (numpy: mean от пары = сумма/2).
/// `п` без NaN, непустой.
fn медиана(п: &[f64]) -> f64 {
    let mut в: Vec<f64> = п.to_vec();
    в.sort_unstable_by(|x, y| x.total_cmp(y));
    let м = в.len();
    if м % 2 == 1 {
        в[м / 2]
    } else {
        (в[м / 2 - 1] + в[м / 2]) / 2.0
    }
}

/// `укладка._тело` для уже отфильтрованных `> 0` значений (непусто): медиана, срез на трёх
/// медианах, сортировка, накопление подряд, `searchsorted(c, 0.5·c[-1])` (левая граница).
fn тело(п: &[f64]) -> f64 {
    let мед = медиана(п);
    let порог = 3.0 * мед;
    let mut в: Vec<f64> = п.iter().map(|&x| минимум(x, порог)).collect();
    в.sort_unstable_by(|x, y| x.total_cmp(y));
    let mut с = vec![0.0f64; в.len()];
    let mut акк = 0.0;
    for (i, &x) in в.iter().enumerate() {
        акк = акк + x;
        с[i] = акк;
    }
    let цель = 0.5 * с[с.len() - 1];
    let (mut ло, mut ии) = (0usize, с.len());
    while ло < ии {
        let м = (ло + ии) / 2;
        if с[м] < цель {
            ло = м + 1;
        } else {
            ии = м;
        }
    }
    в[ло.min(в.len() - 1)]
}

/// `np.bincount(ин, weights=вес, minlength=n)` — накопление в порядке индексов входа.
fn бинкаунт(ин: &[usize], вес: &[f64], n: usize) -> Vec<f64> {
    let mut out = vec![0.0f64; n];
    for (&i, &w) in ин.iter().zip(вес.iter()) {
        out[i] += w;
    }
    out
}

/// `np.max` по всему массиву: любой NaN делает результат NaN (Rust `f64::max` — нет).
fn максимум_все(a: &[f64]) -> f64 {
    let mut м = a[0];
    for &x in &a[1..] {
        м = максимум(м, x);
    }
    м
}

/// Усечение к нулю — Python `int(float)`.
#[inline]
fn обрезок(x: f64) -> i64 {
    x as i64
}

/// `укладка._зона_кома` (1760–1808) побитово. 0 — зона записана, 1 — ответ None
/// (краски нет / столба у конца нет / окно вырождено). Буферы выходов — ёмкостью bh·bw;
/// фактические (y0, x0, h, w) возвращаются в `meta`.
#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub unsafe extern "C" fn tail_zona_f64(
    kom: *const f64,                 // (n, nm) сгусток срыва
    d: *const f64,                   // (n, nm) краска следа
    xl: *const f64, yl: *const f64,  // (n, nm) места прядей на холсте
    u: *const f64,                   // (nm,) место пряди поперёк кисти, px
    n: usize, nm: usize,
    v: *const f64,                   // (bh, bw) свежая плёнка кадра
    bh: usize, bw: usize, w_кисти: f64,
    к: *const f64,                   // Ч._КОМ (15)
    зона_о: *mut u8, прядь_о: *mut i64, путь_о: *mut f64,
    meta: *mut i64,                  // [y0, x0, h, w]
) -> i32 {
    let к = std::slice::from_raw_parts(к, 15);
    let ком = std::slice::from_raw_parts(kom, n * nm);
    let д = std::slice::from_raw_parts(d, n * nm);
    let хл = std::slice::from_raw_parts(xl, n * nm);
    let ул = std::slice::from_raw_parts(yl, n * nm);
    let ю = std::slice::from_raw_parts(u, nm);
    let пл = std::slice::from_raw_parts(v, bh * bw);

    let краски: Vec<f64> = (0..n)
        .map(|i| {
            parная_сумма(&д[i * nm..(i + 1) * nm]) + parная_сумма(&ком[i * nm..(i + 1) * nm])
        })
        .collect();
    if !краски.iter().any(|&x| x != 0.0) {
        return 1;
    }
    let поз: Vec<f64> = краски.iter().copied().filter(|&x| x > 0.0).collect();
    if поз.is_empty() {
        return 1; // оригинал упал бы на пустом median — считаем «зоны нет»
    }
    let порог = 0.25 * медиана(&поз);
    let mut посл = usize::MAX;
    for (i, &x) in краски.iter().enumerate() {
        if x >= порог {
            посл = i;
        }
    }
    if посл == usize::MAX {
        return 1;
    }
    let xm: Vec<f64> =
        (0..n).map(|i| parная_сумма(&хл[i * nm..(i + 1) * nm]) / (nm as f64)).collect();
    let ym: Vec<f64> =
        (0..n).map(|i| parная_сумма(&ул[i * nm..(i + 1) * nm]) / (nm as f64)).collect();
    let (xmп, ymп) = (xm[посл], ym[посл]);

    // ── _столб(V, xm[посл], ym[посл], W) > К[9]? (окно в шах, порог) ─────────────────────
    let рс = (1.5 * к[5] * w_кисти).ceil() as i64; // int(ceil((1.5·К5)·W))
    let (ів, ів_) = (обрезок(xmп), обрезок(ymп));
    let (іні, кін) = ((ів_ - рс).max(0) as usize, (ів_ + рс + 2).min(bh as i64) as usize);
    let (жні, жкін) = ((ів - рс).max(0) as usize, (ів + рс + 2).min(bw as i64) as usize);
    let mut окн: Vec<f64> = Vec::new();
    for i in (іні..кін).step_by(2) {
        for j in (жні..жкін).step_by(2) {
            let x = пл[i * bw + j];
            if x > 0.0 {
                окн.push(x);
            }
        }
    }
    let столб = if окн.is_empty() {
        0.0
    } else {
        максимум_все(пл) / тело(&окн)
    };
    if столб <= к[9] {
        return 1; // и NaN, и «ниже порога» — «нет» (сравнения IEEE, как у numpy-скаляров)
    }

    // ── до, ряды, окно конца хода ────────────────────────────────────────────────────────
    let до: Vec<f64> = (0..n).map(|i| hypot(xm[i] - xmп, ym[i] - ymп)).collect();
    let к5w = к[5] * w_кисти;
    let сгустки: Vec<bool> = (0..n)
        .map(|i| ком[i * nm..(i + 1) * nm].iter().any(|&x| x != 0.0))
        .collect();
    let ряды: Vec<bool> = (0..n)
        .map(|i| (сгустки[i] || i > посл || до[i] <= к5w) && краски[i] > 0.0)
        .collect();
    // iy/ix — все (ряд, прядь) отобранных строк (Yл[ряды], Xл[ряды] — целая матрица)
    let mut іі: Vec<i64> = Vec::new();
    let mut жж: Vec<i64> = Vec::new();
    for i in 0..n {
        if ряды[i] {
            for t in 0..nm {
                іі.push(ул[i * nm + t].round_ties_even() as i64);
                жж.push(хл[i * nm + t].round_ties_even() as i64);
            }
        }
    }
    let r = (к5w).ceil() as i64;
    let (imin, imax) = (*іі.iter().min().unwrap(), *іі.iter().max().unwrap());
    let (жmin, жmax) = (*жж.iter().min().unwrap(), *жж.iter().max().unwrap());
    let у0 = (imin - 2).min(обрезок(ymп) - r).max(0);
    let у1 = (imax + 3).max(обрезок(ymп) + r + 2).min(bh as i64);
    let х0 = (жmin - 2).min(обрезок(xmп) - r).max(0);
    let х1 = (жmax + 3).max(обрезок(xmп) + r + 2).min(bw as i64);
    if у1 <= у0 || х1 <= х0 {
        return 1;
    }
    let (h, w) = ((у1 - у0) as usize, (х1 - х0) as usize);
    let mut зона = vec![0u8; h * w];
    for (&а, &б) in іі.iter().zip(жж.iter()) {
        let і = (а - у0).clamp(0, h as i64 - 1) as usize;
        let ж = (б - х0).clamp(0, w as i64 - 1) as usize;
        зона[і * w + ж] = 1;
    }
    // двойной `_соседи` по 0/1 = OR 5×5 (считается от базы — уже записанные единицы
    // не должны подхватываться, иначе каскад); затем круг радиуса К5·W вокруг (xm[посл], ym[посл])
    let база = зона.clone();
    let rr = к5w * к5w;
    for i in 0..h {
        let dy = ((i as i64 + у0) as f64) - ymп;
        let dy2 = dy * dy;
        for ж in 0..w {
            let mut є = база[i * w + ж] != 0;
            if !є {
                'обхід: for а in (i as i64 - 2)..=(i as i64 + 2) {
                    if а < 0 || (а as usize) >= h {
                        continue;
                    }
                    for б in (ж as i64 - 2)..=(ж as i64 + 2) {
                        if б >= 0 && (б as usize) < w && база[а as usize * w + б as usize] != 0 {
                            є = true;
                            break 'обхід;
                        }
                    }
                }
            }
            if !є {
                let dx = ((ж as i64 + х0) as f64) - xmп;
                є = (dx * dx + dy2) <= rr;
            }
            зона[i * w + ж] = є as u8;
        }
    }

    // ── пряди окна ───────────────────────────────────────────────────────────────────────
    let свої: Vec<usize> = (0..n)
        .filter(|&i| ряды[i] || до[i] <= (1.25 * к[5]) * w_кисти)
        .collect();
    let с = свої[0];
    let umax = ю.iter().copied().fold(f64::NEG_INFINITY, |a, b| a.max(b));
    let umin0 = ю.iter().copied().fold(f64::INFINITY, |a, b| a.min(b));
    let через = {
        let числ = (nm - 1).max(1) as f64;
        let знам = (umax - umin0).max(1e-6);
        ((числ / знам) + 1e-6) as i64
    }
    .max(1) as usize;
    let стовп = (nm + через - 1) / через;
    let строк = n - с;
    let mut хо = vec![0.0f64; строк * стовп];
    let mut йо = vec![0.0f64; строк * стовп];
    let mut юс = vec![0.0f64; стовп]; // u[::через] — он же источник umin для `прядь`
    for (q, jj) in (0..nm).step_by(через).enumerate() {
        юс[q] = ю[jj];
    }
    for r in 0..строк {
        for (q, jj) in (0..nm).step_by(через).enumerate() {
            хо[r * стовп + q] = хл[(с + r) * nm + jj];
            йо[r * стовп + q] = ул[(с + r) * nm + jj];
        }
    }
    let mut пуст = vec![0.0f64; строк * стовп];
    for q in 0..стовп {
        let mut акк = 0.0;
        for r in 1..строк {
            акк = акк
                + hypot(
                    хо[r * стовп + q] - хо[(r - 1) * стовп + q],
                    йо[r * стовп + q] - йо[(r - 1) * стовп + q],
                );
            пуст[r * стовп + q] = акк;
        }
    }
    let назад = (0..=посл).find(|&i| до[i] <= (0.5 * к[5]) * w_кисти).unwrap();
    let довжина = до[назад];
    let mut вверх = vec![0.0f64; стовп];
    if !(довжина <= 1.0) {
        for q in 0..стовп {
            let jj = q * через;
            вверх[q] = ((хл[посл * nm + jj] - xmп) * (xmп - xm[назад])
                + (ул[посл * nm + jj] - ymп) * (ymп - ym[назад]))
                / довжина;
        }
    }
    let баз = посл.saturating_sub(с);
    let базовий: Vec<f64> = пуст[баз * стовп..(баз + 1) * стовп].to_vec();
    for r in 0..строк {
        for q in 0..стовп {
            пуст[r * стовп + q] = (пуст[r * стовп + q] - базовий[q]) + вверх[q];
        }
    }
    // Xо[свои − с] — если своих рядов меньше, чем строк от `с`
    let (ро, уо, по) = if свої.len() < строк {
        let mut a = vec![0.0f64; свої.len() * стовп];
        let mut b = vec![0.0f64; свої.len() * стовп];
        let mut c = vec![0.0f64; свої.len() * стовп];
        for (t, &і) in свої.iter().enumerate() {
            let r = і - с;
            a[t * стовп..(t + 1) * стовп].copy_from_slice(&хо[r * стовп..(r + 1) * стовп]);
            b[t * стовп..(t + 1) * стовп].copy_from_slice(&йо[r * стовп..(r + 1) * стовп]);
            c[t * стовп..(t + 1) * стовп].copy_from_slice(&пуст[r * стовп..(r + 1) * стовп]);
        }
        (a, b, c)
    } else {
        (хо, йо, пуст)
    };
    let рядків = по.len() / стовп;
    let mut де: Vec<usize> = Vec::new();
    let mut вію: Vec<f64> = Vec::new();
    let віп: Vec<f64>;
    let mut буф = Vec::with_capacity(рядків * стовп);
    for r in 0..рядків {
        for q in 0..стовп {
            let і = уо[r * стовп + q].round_ties_even() as i64 - у0;
            let ж = ро[r * стовп + q].round_ties_even() as i64 - х0;
            if і >= 0 && (і as usize) < h && ж >= 0 && (ж as usize) < w {
                де.push(і as usize * w + ж as usize);
                вію.push(юс[q]);
                буф.push(по[r * стовп + q]);
            }
        }
    }
    віп = буф;
    let одиниці = vec![1.0f64; де.len()];
    let mut s0 = бинкаунт(&де, &одиниці, h * w);
    let mut s1 = бинкаунт(&де, &вію, h * w);
    let mut s2 = бинкаунт(&де, &віп, h * w);
    if s0.iter().any(|&x| x == 0.0) {
        // дыры: прядь и путь (и счёт) — от соседей 3×3, точный порядок `_соседи`
        let mut s = vec![0.0f64; h * w * 3];
        for i in 0..h * w {
            s[i * 3] = s0[i];
            s[i * 3 + 1] = s1[i];
            s[i * 3 + 2] = s2[i];
        }
        let сус = соседи(&s, h, w, 3);
        for i in 0..h * w {
            if s0[i] == 0.0 {
                s0[i] = сус[i * 3];
                s1[i] = сус[i * 3 + 1];
                s2[i] = сус[i * 3 + 2];
            }
        }
    }
    let umin = юс.iter().copied().fold(f64::INFINITY, |a, b| a.min(b));
    let (зо, пр, пу) = (
        std::slice::from_raw_parts_mut(зона_о, h * w),
        std::slice::from_raw_parts_mut(прядь_о, h * w),
        std::slice::from_raw_parts_mut(путь_о, h * w),
    );
    for i in 0..h * w {
        let є = s0[i] > 0.0;
        let ділить = if є { s0[i] } else { 1.0 };
        зо[i] = зона[i];
        пр[i] = if є {
            (s1[i] / ділить - umin).round_ties_even() as i64
        } else {
            -1
        };
        пу[i] = s2[i] / ділить;
    }
    *meta = у0;
    *meta.add(1) = х0;
    *meta.add(2) = h as i64;
    *meta.add(3) = w as i64;
    0
}

/// `укладка._осел` (1847–1964) побитово. 1 — no-op (оригиналы возвращаются как есть),
/// 0 — переписаны `v_о` (кадр целиком: копия + окно) и, при цвете, `ц_о`.
#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub unsafe extern "C" fn tail_osel_f64(
    v0: *const f64, hv: usize, hw: usize, // плёнка кадра (hv, hw)
    ц0: *const f64,                       // цвет (hv, hw, 3) или null
    зу: usize, зx: usize, h: usize, w: usize,
    зона: *const u8, прядь: *const i64, путь: *const f64, // (h, w) из `tail_zona_f64`
    w_кисти: f64, одна: u8,
    к: *const f64,                        // Ч._КОМ (15)
    v_о: *mut f64, ц_о: *mut f64,
) -> i32 {
    let к = std::slice::from_raw_parts(к, 15);
    let кадра = hv * hw;
    let ф = std::slice::from_raw_parts(v0, кадра);
    let з = std::slice::from_raw_parts(зона, h * w);
    let р = std::slice::from_raw_parts(прядь, h * w);
    let пт = std::slice::from_raw_parts(путь, h * w);
    let поле = (0.5 * к[5] * w_кисти).round_ties_even() as i64;
    let (оу, оx) = (зу.saturating_sub(поле as usize), зx.saturating_sub(поле as usize));
    let (ву, вс) = ((зу + h + поле as usize).min(hv), (зx + w + поле as usize).min(hw));
    let mut коло: Vec<f64> = Vec::new();
    for i in оу..ву {
        for ж in оx..вс {
            let x = ф[i * hw + ж];
            if x > 0.0 {
                коло.push(x);
            }
        }
    }
    if коло.is_empty() {
        return 1;
    }
    let тіло = тело(&коло);
    let пор7 = к[7] * тіло;
    let в: Vec<f64> = (0..h)
        .flat_map(|i| &ф[(зу + i) * hw + зx..(зу + i) * hw + зx + w])
        .copied()
        .collect();
    let в_пр: Vec<bool> = р.iter().map(|&x| x >= 0).collect();
    let мска: Vec<bool> = (0..h * w).map(|k| з[k] != 0 && в_пр[k]).collect();
    let пор8 = к[8] * тіло;
    let ком: Vec<bool> = (0..h * w).map(|k| мска[k] && в[k] > пор8).collect();
    if !ком.iter().any(|&b| b) {
        return 1;
    }
    let n = (*р.iter().max().unwrap_or(&(-1)) + 1) as usize;
    let нн: Vec<usize> = р.iter().map(|&x| if x >= 0 { x as usize } else { 0 }).collect();
    let по_локонах = |а: &[f64], де: Option<&[bool]>| -> Vec<f64> {
        let mut out = vec![0.0f64; n];
        match де {
            None => {
                for k in 0..h * w {
                    if в_пр[k] {
                        out[р[k] as usize] += а[k];
                    }
                }
            }
            Some(де) => {
                for k in 0..h * w {
                    if де[k] {
                        out[нн[k]] += а[k];
                    }
                }
            }
        }
        out
    };

    let ра = (((к[3] * w_кисти).round_ties_even() as i64).max(2)) as usize;
    let ком1: Vec<f64> = ком.iter().map(|&b| if b { 1.0 } else { 0.0 }).collect();
    let укома0 = среднее(&ком1, h, w, ра);
    let порком = 0.5 / (((2 * ра + 1) * (2 * ра + 1)) as f64);
    let укома: Vec<bool> = укома0.iter().map(|&x| x > порком).collect();
    let (рів1, врів): (Vec<f64>, Vec<f64>) = (0..h * w)
        .map(|k| {
            let b = в[k] >= пор7 && !укома[k] && в_пр[k];
            (if b { 1.0 } else { 0.0 }, в[k] * (if b { 1.0 } else { 0.0 }))
        })
        .unzip();
    let зрак = по_локонах(&рів1, None);
    let сумав = по_локонах(&врів, None);
    let лок_тов: Vec<f64> = (0..n)
        .map(|t| if зрак[t] > 0.0 { сумав[t] / максимум(зрак[t], 1.0) } else { тіло })
        .collect();
    let база: Vec<f64> =
        (0..h * w).map(|k| к[6] * минимум(лок_тов[нн[k]], тіло)).collect();
    let вище: Vec<bool> = (0..h * w).map(|k| мска[k] && укома[k] && в[k] > база[k]).collect();
    let плёнка: Vec<f64> = (0..h * w).map(|k| if вище[k] { база[k] } else { в[k] }).collect();
    let сл: Vec<f64> = (0..h * w).map(|k| в[k] - плёнка[k]).collect();
    let гладко = среднее(&плёнка, h, w, ра);
    let ме: Vec<f64> = (0..h * w)
        .map(|k| {
            let а = (к[0] * тіло - гладко[k]) - к[10] * (плёнка[k] - гладко[k]);
            let м2 = if мска[k] && в[k] >= пор7 { 1.0 } else { 0.0 };
            зажать(минимум(а, к[1] * гладко[k]), 0.0, f64::INFINITY) * м2
        })
        .collect();
    let еком = по_локонах(&сл, Some(&вище));
    let вміщує = по_локонах(&ме, None);
    let слпт: Vec<f64> = (0..h * w).map(|k| сл[k] * пт[k]).collect();
    let деком = по_локонах(&слпт, Some(&вище));
    let міс: Vec<usize> = (0..h * w).filter(|&k| ме[k] > 0.0).collect();
    let пмі: Vec<usize> = міс.iter().map(|&k| нн[k]).collect();
    let qм: Vec<f64> = міс.iter().map(|&k| пт[k]).collect();
    let ме́: Vec<f64> = міс.iter().map(|&k| ме[k]).collect();

    let колор = !ц0.is_null() && одна == 0;
    let ств = if колор { 3usize } else { 0usize };
    let ц = if колор { std::slice::from_raw_parts(ц0, кадра * 3) } else { &[][..] };
    let mut кр = vec![0.0f64; n * 3];
    let mut смуга = vec![0i64; n];
    if колор {
        for ch in 0..3 {
            let зб: Vec<f64> = (0..h * w)
                .map(|k| {
                    let к3 = ((зу + k / w) * hw + (зx + k % w)) * 3 + ch;
                    ц[к3] * сл[k]
                })
                .collect();
            let b = по_локонах(&зб, Some(&вище));
            for t in 0..n {
                кр[t * 3 + ch] = b[t];
            }
        }
        let одиниці = vec![1.0f64; пмі.len()];
        let рах = бинкаунт(&пмі, &одиниці, n);
        let mut тон = vec![0.0f64; n * 3];
        for ch in 0..3 {
            let ваг: Vec<f64> = міс
                .iter()
                .map(|&k| ц[((зу + k / w) * hw + (зx + k % w)) * 3 + ch])
                .collect();
            let т = бинкаунт(&пмі, &ваг, n);
            for i in 0..пмі.len() {
                тон[пмі[i] * 3 + ch] = т[пмі[i]] / максимум(рах[пмі[i]], 1.0);
            }
        }
        for t in 1..n {
            let mut мх = 0.0;
            for ch in 0..3 {
                мх = максимум(мх, (тон[t * 3 + ch] - тон[(t - 1) * 3 + ch]).abs());
            }
            смуга[t] = смуга[t - 1] + if мх > к[11] { 1 } else { 0 };
        }
    }

    let h_m = к[0] * тіло;
    let скруг = к[13] * тіло;
    let клин = |а: f64, від: f64, верх: f64| -> f64 {
        let z = максимум(а - від, 0.0);
        минимум(if z < скруг { z * z / (2.0 * скруг) } else { z - 0.5 * скруг }, верх)
    };
    let rb0 = ((к[12] * w_кисти).round_ties_even() as i64).max(1) as usize;
    let mut вал = vec![0.0f64; пмі.len()];
    let (mut йо_, mut йд_, mut я_) = (еком.clone(), деком.clone(), кр.clone()); // «ідёт»
    let (mut є, mut дн, mut кн) = (
        vec![0.0f64; n],
        vec![0.0f64; n],
        vec![0.0f64; n * 3],
    );
    for круг in 0..3usize {
        let прийм: Vec<bool> = (0..n).map(|t| вміщує[t] > є[t]).collect();
        let рб = (rb0 << круг).min(n - 1);
        let скільк = {
            let mut с = vec![0.0f64; n];
            for dd in 0..(2 * рб + 1) {
                let d = dd as i64 - рб as i64;
                let (а0, а1) = (d.max(0) as usize, n - (-d).max(0) as usize);
                let б0 = (-d).max(0) as usize;
                for t in 0..(а1 - а0) {
                    let (а, б) = (а0 + t, б0 + t);
                    с[б] += if прийм[а] && смуга[а] == смуга[б] { 1.0 } else { 0.0 };
                }
            }
            с
        };
        let mut e2 = vec![0.0f64; n];
        let mut г2 = vec![0.0f64; n];
        let mut к2 = vec![0.0f64; n * 3];
        for t in 0..n {
            if скільк[t] == 0.0 {
                e2[t] = йо_[t];
                г2[t] = йд_[t];
                for ch in 0..ств {
                    к2[t * 3 + ch] = я_[t * 3 + ch];
                }
            }
        }
        for dd in 0..(2 * рб + 1) {
            let d = dd as i64 - рб as i64;
            let (а0, а1) = (d.max(0) as usize, n - (-d).max(0) as usize);
            let б0 = (-d).max(0) as usize;
            for t in 0..(а1 - а0) {
                let (а, б) = (а0 + t, б0 + t);
                let доля = (if прийм[а] && смуга[а] == смуга[б] { 1.0 } else { 0.0 })
                    / максимум(скільк[б], 1.0);
                e2[а] += йо_[б] * доля;
                г2[а] += йд_[б] * доля;
                for ch in 0..ств {
                    к2[а * 3 + ch] += я_[б * 3 + ch] * доля;
                }
            }
        }
        for t in 0..n {
            є[t] += e2[t];
            дн[t] += г2[t];
            for ch in 0..ств {
                кн[t * 3 + ch] += к2[t * 3 + ch];
            }
        }
        let ість: Vec<usize> = (0..пмі.len()).filter(|&t| є[пмі[t]] > 0.0).collect();
        let pe: Vec<usize> = ість.iter().map(|&t| пмі[t]).collect();
        let діл: Vec<f64> = (0..n).map(|t| дн[t] / максимум(є[t], 1e-300)).collect();
        let від: Vec<f64> = ість
            .iter()
            .map(|&t| (qм[t] - діл[пмі[t]]).abs() * ((к[2] * тіло) / w_кисти))
            .collect();
        let верх: Vec<f64> = ість.iter().enumerate().map(|(i, &t)| {
            максимум(ме́[t] - к[14] * від[i], 0.0)
        }).collect();
        let максвід = if від.is_empty() {
            0.0
        } else {
            від.iter().copied().fold(f64::NEG_INFINITY, f64::max)
        };
        let mut ло = vec![0.0f64; n];
        let mut хі = vec![h_m + скруг + максвід; n];
        for _ in 0..(к[4] as usize) {
            let а: Vec<f64> = (0..n).map(|t| 0.5 * (ло[t] + хі[t])).collect();
            let ваг: Vec<f64> = (0..pe.len()).map(|i| клин(а[pe[i]], від[i], верх[i])).collect();
            let с2 = бинкаунт(&pe, &ваг, n);
            for t in 0..n {
                if с2[t] < є[t] {
                    ло[t] = а[t];
                } else {
                    хі[t] = а[t];
                }
            }
        }
        let кл: Vec<f64> = (0..pe.len()).map(|i| клин(хі[pe[i]], від[i], верх[i])).collect();
        let с = бинкаунт(&pe, &кл, n);
        for (i, &t) in ість.iter().enumerate() {
            вал[t] = кл[i] * минимум(є[pe[i]] / максимум(с[pe[i]], 1e-300), 1.0);
        }
        let остат: Vec<f64> = (0..n)
            .map(|t| if є[t] - с[t] > 1e-6 * тіло { є[t] - с[t] } else { 0.0 })
            .collect();
        if !остат.iter().any(|&x| x != 0.0) || круг == 2 {
            break;
        }
        let дол: Vec<f64> = (0..n).map(|t| остат[t] / максимум(є[t], 1e-300)).collect();
        let (нд, нк): (Vec<f64>, Vec<f64>) = {
            let nd = (0..n).map(|t| дн[t] * дол[t]).collect();
            let nk = (0..n * 3).map(|i| кн[i] * дол[i / 3]).collect();
            (nd, nk)
        };
        йо_ = остат;
        йд_ = нд;
        я_ = нк;
        for t in 0..n {
            є[t] -= йо_[t];
            дн[t] -= йд_[t];
            for ch in 0..ств {
                кн[t * 3 + ch] -= я_[t * 3 + ch];
            }
        }
    }
    let одиниці = vec![1.0f64; пмі.len()];
    let _ = &одиниці;
    let лёг = бинкаунт(&пмі, &вал, n);
    for (i, &t) in пмі.iter().enumerate() {
        вал[i] *= є[t] / максимум(лёг[t], 1e-300);
    }
    let mut шар = vec![0.0f64; h * w];
    for (i, &k) in міс.iter().enumerate() {
        шар[k] = вал[i];
    }
    if (0..h * w).any(|k| (лёг[нн[k]] <= 0.0 && є[нн[k]] > 0.0) && вище[k]) {
        for k in 0..h * w {
            if (лёг[нн[k]] <= 0.0 && є[нн[k]] > 0.0) && вище[k] {
                шар[k] = сл[k] * (є[нн[k]] / максимум(еком[нн[k]], 1e-300));
            }
        }
    }
    std::ptr::copy_nonoverlapping(v0, v_о, кадра);
    let вво = std::slice::from_raw_parts_mut(v_о, кадра);
    for k in 0..h * w {
        let тронуто = шар[k] > 0.0 || вище[k];
        if тронуто {
            вво[(зу + k / w) * hw + зx + k % w] = плёнка[k] + шар[k];
        }
    }
    if колор {
        std::ptr::copy_nonoverlapping(ц0, ц_о, кадра * 3);
        let цво = std::slice::from_raw_parts_mut(ц_о, кадра * 3);
        for k in 0..h * w {
            if шар[k] > 0.0 || вище[k] {
                let баз = ((зу + k / w) * hw + (зx + k % w)) * 3;
                for ch in 0..3 {
                    let цн = (ц[баз + ch] * плёнка[k]
                        + (кн[нн[k] * 3 + ch] / максимум(є[нн[k]], 1e-300)) * шар[k])
                        / максимум(плёнка[k] + шар[k], 1e-12);
                    цво[баз + ch] = цн;
                }
            }
        }
    }
    0
}

/// `укладка._сомкнуть` (583–618) побитово: цикл растекания плёнки по рамке. Рамку, склон
/// (`_склон_кромки` со scipy) и финальную сборку делает Python — здесь ровно numpy-цикл:
/// `s = b + V` (или `b + V/e`); `подв = (min(V/V0,1))^степень·dt (·e)`; потоки по парам
/// соседних пикселей внутри следа; `ушло` — четыре накопления в порядке строк оригинала;
/// `доля = min(V/max(ушло,1e-12),1)`; затем `V[:, :-1] += вл-впр` и `V[:, 1:] += впр-вл`
/// (правая половина получает оба сложения подряд), затем вертикали. Порядок шагов тот же.
/// `v` — копия окна (пишется на месте), `b`/`м`/`е` — те же окна; `е` — null, если склона нет.
#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub unsafe extern "C" fn tail_somknut_f64(
    v: *mut f64, b: *const f64, м: *const u8, е: *const f64,
    h: usize, w: usize,
    v0: f64, dt: f64, степень: f64, n: i64,
) {
    let n = if n < 0 { 0usize } else { n as usize };
    let hw = h * w;
    if n == 0 || hw == 0 {
        return;
    }
    let v = std::slice::from_raw_parts_mut(v, hw);
    let b = std::slice::from_raw_parts(b, hw);
    let м = std::slice::from_raw_parts(м, hw);
    let е: Option<&[f64]> = if е.is_null() {
        None
    } else {
        Some(std::slice::from_raw_parts(е, hw))
    };
    let mut s = vec![0.0f64; hw];
    let mut подв = vec![0.0f64; hw];
    let mut ушло = vec![0.0f64; hw];
    let гор = h.saturating_sub(1);
    let вэр = w.saturating_sub(1);
    let mut вправо = vec![0.0f64; h * вэр]; // рёбра i×(w−1)
    let mut влево = vec![0.0f64; h * вэр];
    let mut вниз = vec![0.0f64; гор * w]; // рёбра (h−1)×w
    let mut вверх = vec![0.0f64; гор * w];
    for _ in 0..n {
        match е {
            Some(е) => {
                for k in 0..hw {
                    s[k] = b[k] + v[k] / е[k];
                    подв[k] = pow(минимум(v[k] / v0, 1.0), степень) * dt * е[k];
                }
            }
            None => {
                for k in 0..hw {
                    s[k] = b[k] + v[k];
                    подв[k] = pow(минимум(v[k] / v0, 1.0), степень) * dt;
                }
            }
        }
        for i in 0..h {
            for j in 0..вэр {
                let к = i * w + j;
                let по = if м[к] != 0 && м[к + 1] != 0 { 1.0 } else { 0.0 };
                let dx = (s[к] - s[к + 1]) * по;
                вправо[i * вэр + j] = максимум(dx, 0.0) * подв[к];
                влево[i * вэр + j] = максимум(-dx, 0.0) * подв[к + 1];
            }
        }
        for i in 0..гор {
            for j in 0..w {
                let к = i * w + j;
                let по = if м[к] != 0 && м[к + w] != 0 { 1.0 } else { 0.0 };
                let dy = (s[к] - s[к + w]) * по;
                вниз[i * w + j] = максимум(dy, 0.0) * подв[к];
                вверх[i * w + j] = максимум(-dy, 0.0) * подв[к + w];
            }
        }
        for x in ушло.iter_mut() {
            *x = 0.0;
        }
        for i in 0..h {
            for j in 0..вэр {
                ушло[i * w + j] += вправо[i * вэр + j];
            }
        }
        for i in 0..h {
            for j in 0..вэр {
                ушло[i * w + j + 1] += влево[i * вэр + j];
            }
        }
        for i in 0..гор {
            for j in 0..w {
                ушло[i * w + j] += вниз[i * w + j];
            }
        }
        for i in 0..гор {
            for j in 0..w {
                ушло[(i + 1) * w + j] += вверх[i * w + j];
            }
        }
        for k in 0..hw {
            s[k] = минимум(v[k] / максимум(ушло[k], 1e-12), 1.0); // `доля`
        }
        for i in 0..h {
            for j in 0..вэр {
                let к = i * w + j;
                вправо[i * вэр + j] *= s[к];
                влево[i * вэр + j] *= s[к + 1];
            }
        }
        for i in 0..гор {
            for j in 0..w {
                let к = i * w + j;
                вниз[i * w + j] *= s[к];
                вверх[i * w + j] *= s[к + w];
            }
        }
        for i in 0..h {
            for j in 0..вэр {
                let р = i * вэр + j;
                v[i * w + j] += влево[р] - вправо[р];
            }
        }
        for i in 0..h {
            for j in 0..вэр {
                let р = i * вэр + j;
                v[i * w + j + 1] += вправо[р] - влево[р];
            }
        }
        for i in 0..гор {
            for j in 0..w {
                let р = i * w + j;
                v[i * w + j] += вверх[р] - вниз[р];
            }
        }
        for i in 0..гор {
            for j in 0..w {
                let р = i * w + j;
                v[(i + 1) * w + j] += вниз[р] - вверх[р];
            }
        }
    }
}

/// Каркас кадра всего хвоста (`PLAN_STROKE_RUN` §4 «Вход»). Плоский кадр указателей +
/// скаляры + PCG-состояния двух потоков. Пока `stroke_tail_f64` отвечает только пригодность:
/// перенесённые стадии живут отдельными экспортами (`tail_valik_f64`), полный хвост — дальше
/// по плану; отказ (0) — мазок целиком делает Python.
#[repr(C)]
pub struct Хвост {
    // редкие ветки: 1 = ядро не берёт мазок (мастихин, мягкая, рвёт/скупо, обмен, …)
    pub мастихин: u8,
    pub мяг: u8,
    pub чистая: u8,
    pub рвёт: u8,
    pub скупо: u8,
    pub жк: u8,
    pub край: u8,
    pub тон: u8,
    pub тон_бор: u8,
    pub по_месту: u8,
    pub стыки: u8,
    pub пучок: u8,
    pub угол_м: u8,
    pub посадка_м: u8,
    pub край_места: u8,
    pub бока: u8,
    pub тонко_г: u8,
    pub берёт: u8,
    pub вал: u8,
    pub струи: u8,
    pub обмен: u8,
    pub низ: u8,
    pub пропуск: u8,
    pub перепад: u8,
    pub держит: u8,
    pub есть: u8,
    pub концы: u8,
    pub пятно_м: u8,
    pub ровно: u8,
    pub замер: u8,
    pub перед_записью: u8,
    pub масть: u8, // форма != 'плоская' с валиком и т. п. редкости укладки
    // плоский кадр G–M (всё уже массивы движка; ядро пишет в размеченные mut)
    pub d: *mut f64,       // (n, nm) сборка следа → D
    pub x: *const f64,     // (n, nm) места кончиков Xл
    pub y: *const f64,     // (n, nm) места кончиков Yл
    pub i0: *const i64,    // (n,) шаг → путь
    pub i1: *const i64,
    pub f0: *const f64,
    pub f1: *const f64,
    pub г: *const i64,     // (nm,) выборка профиля → гребень
    pub вых: *const f64,   // (nc, nr)
    pub сыт: *const f64,   // (nc, nr)
    pub цв: *const f64,    // (nc, nr, 2·полос)
    pub сгус: *const f64,  // (nc, nr)
    pub неровн: *const f64,
    pub профиль: *const f64, // (n, nm) профиль борозд
    pub кас_у: *const f64,   // (n, nm)
    pub p: *const f64,       // (n,) нажим
    pub расп: *const f64,    // (n,)
    pub u: *const f64,       // (nm,) места на кисти
    pub pcg: *mut u64,       // 6 u64: знак валика (2679)
    pub pcg_в: *mut u64,     // 6 u64: тон гребня по ходу (2750)
    pub rect: *mut i64,      // (4) ответ: прямоугольник записанного следа
    // скаляры (законы живёт движок, числа приходят из обвязки — как в `_Цикл`)
    pub w: f64,
    pub h: f64,
    pub mt: f64,
    pub tau: f64,
    pub gusto: f64,
    pub shir: f64,
    pub ds: f64,
    pub shag_k: f64,
    pub mutnost: f64,
    pub razbavitel: f64,
    pub rovno: f64,
    pub neprozr: f64,
    pub eps: f64,
    pub n: usize,
    pub nm: usize,
    pub nc: usize,
    pub nr: usize,
    pub полос2: usize,
}

/// Годность кадра: 1 = ядро возьмёт мазок целиком (когда хвост досчитан), 0 = отказ.
/// Хвост целиком ещё не считается: стадии выходят отдельными экспортами (`tail_valik_f64`).
#[no_mangle]
pub unsafe extern "C" fn stroke_tail_f64(f: *const Хвост) -> i32 {
    let f = &*f;
    let редкий = (f.мастихин
        | f.мяг
        | f.рвёт
        | f.скупо
        | f.жк
        | f.край
        | f.тон
        | f.тон_бор
        | f.по_месту
        | f.стыки
        | f.пучок
        | f.угол_м
        | f.посадка_м
        | f.край_места
        | f.бока
        | f.тонко_г
        | f.берёт
        | f.вал
        | f.струи
        | f.обмен
        | f.низ
        | f.пропуск
        | f.перепад
        | f.держит
        | f.есть
        | f.концы
        | f.пятно_м
        | f.замер
        | f.перед_записью
        | f.масть)
        | (f.чистая << 1)
        | (f.ровно << 2);
    if редкий != 0 {
        return 0;
    }
    let пусто = f.d.is_null() as u32
        | f.x.is_null() as u32
        | f.y.is_null() as u32
        | f.i0.is_null() as u32
        | f.i1.is_null() as u32
        | f.f0.is_null() as u32
        | f.f1.is_null() as u32
        | f.г.is_null() as u32
        | f.вых.is_null() as u32
        | f.сыт.is_null() as u32
        | f.цв.is_null() as u32
        | f.сгус.is_null() as u32
        | f.неровн.is_null() as u32
        | f.профиль.is_null() as u32
        | f.кас_у.is_null() as u32
        | f.p.is_null() as u32
        | f.расп.is_null() as u32
        | f.u.is_null() as u32
        | f.pcg.is_null() as u32
        | f.pcg_в.is_null() as u32
        | f.rect.is_null() as u32;
    if пусто != 0 {
        return 0;
    }
    // хвост целиком ещё не считается: мазок делает Python
    0
}
