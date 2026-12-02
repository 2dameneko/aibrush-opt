// approx.rs — П15: f32-варианты плотных ядер + IIR-`ровнять`. НОВЫЕ экспорты, старые не тронуты:
//
//   spolsh_f32        — `_сплошь` f32 (1-D поля отсчётов: трафик вдвое меньше);
//   ton_borozdy_f32   — `тон_борозды` f32 (поля f32, cumsum в f64, pow/exp как были в f64);
//   vmeshat_f32       — `_вмешать` f32: K/S пересчёт прямо в Rust (в_кс/из_кс — элементные +
//                       матрицы 12×3, BLAS-порядок для побитовости больше не нужен);
//   razrownyat_f32    — `_разровнять` f32 (коробки `один::<f32>`, суммы в f64);
//   rovnyat_f32       — `_ровнять` f32: поля f32, тройные коробки f32, K/S в Rust;
//   rovnyat_iir_f32   — тот же f32-`ровнять`, но везде, где FIR-коробка(ы), стоит рекурсивная
//                       гауссиана (gauss.rs) с σ, равной эквивалентной дисперсии коробки:
//                       σ²(N·коробок, r) = N·((2r+1)²−1)/12.
//
// Приёмка P15 — НЕ побитовость, а «визуально почти неотличимо»; дефолт (f64-ядра) не менялся.
// Мост native.py вызывает их под флагом KIST_ПРИБЛ; бенч out/_p15_cpuapprox — напрямую.

use crate::gauss::{gauss_iir_ch_f32, gauss_iir_f32, gauss_scratch_len};
use crate::masks::{дыры_в, круг_в, мениск_в, рамка_под, шов_в};
use crate::{зажать, максимум, один, три, каналы, каналы2};
use std::slice;

extern "C" {
    fn pow(x: f64, y: f64) -> f64;
    fn exp(x: f64) -> f64;
}

// ─────────────────────────────────────────────── K/S прямо в Rust (f32)
// копия `краска.в_кс`/`из_кс`: отражение = зажать(rgb)·БАЗИС.T по полосам; к = (1−r)²/(2r)·s;
// обратно: q = K/S, r = 1+q−√(q²+2q), rgb = (r−пол)/(потолок−пол)·ОБРАТНО.T, зажать 0..1.

#[allow(clippy::too_many_arguments)]
#[inline]
unsafe fn в_кс_f32(
    цв: *const f32,            // (n, 3)
    n: usize,
    полос: usize,
    базис: *const f32,         // (полос, 3) C-порядок
    пол: f32,
    потолок: f32,
    рассеяние: f32,
    out: *mut f32,             // (n, 2·полос)
) {
    let два = 2 * полос;
    for к in 0..n {
        let ж = полоска_rgb(цв, к);
        for с in 0..полос {
            let b = std::slice::from_raw_parts(базис.add(с * 3), 3);
            let р = пол + (потолок - пол) * (ж[0] * b[0] + ж[1] * b[1] + ж[2] * b[2]);
            let s = р + рассеяние;
            let k = (1.0 - р) * (1.0 - р) / (2.0 * р) * s;
            *out.add(к * два + с) = k;
            *out.add(к * два + полос + с) = s;
        }
    }
}

#[allow(clippy::too_many_arguments)]
#[inline]
unsafe fn из_кс_f32(
    кс: *const f32,            // (n, 2·полос)
    n: usize,
    полос: usize,
    обратно: *const f32,       // (3, полос) C-порядок
    пол: f32,
    потолок: f32,
    out: *mut f32,             // (n, 3)
) {
    let два = 2 * полос;
    let mut т = [0f32; 32];
    for к in 0..n {
        for с in 0..полос {
            let q = (*кс.add(к * два + с)).max(0.0) / (*кс.add(к * два + полос + с)).max(1e-9);
            let r = 1.0 + q - (q * q + 2.0 * q).sqrt();
            т[с] = (r - пол) / (потолок - пол);
        }
        for j in 0..3 {
            let о = std::slice::from_raw_parts(обратно.add(j * полос), полос);
            let mut с = 0f32;
            for ч in 0..полос {
                с += т[ч] * о[ч];
            }
            *out.add(к * 3 + j) = с.clamp(0.0, 1.0);
        }
    }
}

#[inline]
unsafe fn полоска_rgb(цв: *const f32, к: usize) -> [f32; 3] {
    [
        (*цв.add(к * 3)).clamp(0.0, 1.0),
        (*цв.add(к * 3 + 1)).clamp(0.0, 1.0),
        (*цв.add(к * 3 + 2)).clamp(0.0, 1.0),
    ]
}

// сумма f32-поля в f64 — для скалярных множителей (побитовость np.sum в f32-сценарии не нужна)
#[inline]
unsafe fn сумма_f32вf64(а: &[f32]) -> f64 {
    let mut с = 0f64;
    for x in а {
        с += *x as f64;
    }
    с
}

// ─────────────────────────────────────────────── spolsh_f32
#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub unsafe extern "C" fn spolsh_f32(
    xs: *const f32,
    ys: *const f32,
    веса: *const *const f32,
    xs_out: *mut f32,
    ys_out: *mut f32,
    веса_out: *mut *mut f32,
    k_полей: usize,
    x_м: *const f32,
    y_м: *const f32,
    d_м: *const f32,
    ii: *const i64,
    jj: *const i64,
    n0: usize,
    nx: usize,
    n_str: usize,
    nm: usize,
    порог_шага: f64,
    шаг_деления: f64,
    вместимость: usize,
    out_len: *mut usize,
) -> i32 {
    let xs_s = slice::from_raw_parts(xs, nx);
    let ys_s = slice::from_raw_parts(ys, nx);
    let xs_м = slice::from_raw_parts(x_м, n_str * nm);
    let ys_м = slice::from_raw_parts(y_м, n_str * nm);
    let ds_м = slice::from_raw_parts(d_м, n_str * nm);
    let ii_s = slice::from_raw_parts(ii, n0);
    let jj_s = slice::from_raw_parts(jj, n0);

    let mut ки = vec![1i64; n0];
    let mut dx = vec![0f32; n0];
    let mut dy = vec![0f32; n0];
    for i in 0..n0 {
        let пред = if ii_s[i] > 0 { (ii_s[i] - 1) as usize } else { 0 };
        let шёл = ii_s[i] > 0 && ds_м[пред * nm + jj_s[i] as usize] > 0.0;
        if шёл {
            dx[i] = xs_м[ii_s[i] as usize * nm + jj_s[i] as usize]
                  - xs_м[пред * nm + jj_s[i] as usize];
            dy[i] = ys_м[ii_s[i] as usize * nm + jj_s[i] as usize]
                  - ys_м[пред * nm + jj_s[i] as usize];
        }
        let hyp = (dx[i] as f64).hypot(dy[i] as f64);
        ки[i] = if hyp > порог_шага {
            (hyp / шаг_деления).ceil() as i64
        } else {
            1
        };
    }
    if ки.iter().all(|&v| v <= 1) {
        *out_len = nx;
        return 0;
    }

    let mut кто: Vec<usize> = Vec::new();
    let mut база: Vec<i64> = Vec::new();
    let mut нак = 0i64;
    for i in 0..n0 {
        for _ in 0..(ки[i] - 1) {
            кто.push(i);
            база.push(нак);
        }
        нак += ки[i] - 1;
    }
    let m = кто.len();
    let всего = nx + m;
    if всего > вместимость {
        *out_len = всего;
        return -1;
    }
    *out_len = всего;

    let mut t = vec![0f32; m];
    for q in 0..m {
        t[q] = ((q as f64 - база[q] as f64 + 1.0) / ки[кто[q]] as f64) as f32;
    }
    let mut доля = vec![0f32; nx];
    for i in 0..n0 {
        доля[i] = 1.0 / ки[i] as f32;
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
    for c in 0..k_полей {
        let w = slice::from_raw_parts(*веса.add(c), nx);
        let w_o = slice::from_raw_parts_mut(*веса_out.add(c), всего);
        for i in 0..nx {
            w_o[i] = w[i] * доля[i];
        }
        for q in 0..m {
            let i = кто[q];
            w_o[nx + q] = w[i] / ки[i] as f32;
        }
    }
    1
}

// ─────────────────────────────────────────────── ton_borozdy_f32
#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub unsafe extern "C" fn ton_borozdy_f32(
    скреб0: *const f32,
    профиль: *const f32,
    масса: *const f32,
    видно: *const f32,
    ved: *const i64,
    n: usize,
    nv: usize,
    nm: usize,
    недомес: f64,
    ds: f64,
    k0: f64,
    k1: f64,
    k2: f64,
    k3: f64,
    k4: *const f32,
    веса0: f64,
    веса1: f64,
    веса2: f64,
    out: *mut f32,
) {
    if n == 0 || nm == 0 || nv == 0 {
        return;
    }
    let скр = std::slice::from_raw_parts(скреб0, n * nv);
    let проф = std::slice::from_raw_parts(профиль, n * nm);
    let мас = std::slice::from_raw_parts(масса, n * nm);
    let вид = std::slice::from_raw_parts(видно, n * nm);
    let ved_s = std::slice::from_raw_parts(ved, nm);
    let k4s = std::slice::from_raw_parts(k4, 3);

    let проходов = веса0 as usize;
    let mut а = Vec::with_capacity(n * nv);
    а.extend_from_slice(скр);
    for _ in 0..проходов {
        let mut б = vec![0f32; n * nv];
        for i in 0..n {
            let стр = i * nv;
            for j in 0..nv {
                let лев = if j == 0 { стр } else { стр + j - 1 };
                let прав = if j + 1 >= nv { стр + nv - 1 } else { стр + j + 1 };
                let т1 = 0.25 * а[лев];
                let т2 = 0.5 * а[стр + j];
                let т3 = 0.25 * а[прав];
                б[стр + j] = (т1 + т2) + т3;
            }
        }
        а = б;
    }

    let lf = веса2 / ds;
    let l0 = lf as i64 | 1;
    let l = l0.max(1) as usize;
    let верх = l / 2 + 1;
    let низ = l / 2;
    let всего = n + верх + низ;
    let mut cum = vec![0f64; всего * nv]; // накопление в f64: вычитание дальних cumsum в f32 теряет смысл
    {
        let mut нак = vec![0f64; nv];
        for r in 0..всего {
            let src = if r < верх {
                0
            } else if r < верх + n {
                (r - верх) * nv
            } else {
                (n - 1) * nv
            };
            for j in 0..nv {
                нак[j] += а[src + j] as f64;
                cum[r * nv + j] = нак[j];
            }
        }
    }
    let mut скр2 = vec![0f32; n * nv];
    for i in 0..n {
        for j in 0..nv {
            let в_с = cum[(i + l) * nv + j];
            let н_с = cum[i * nv + j];
            скр2[i * nv + j] = а[i * nv + j] - ((в_с - н_с) / l as f64) as f32;
        }
    }

    let mut тём_в = vec![0f32; nm];
    let mut вес_в = vec![0f32; nm];
    for i in 0..n {
        let стр = i * nm;
        let стк = i * nv;
        for j in 0..nm {
            let v_скр = скр2[стк + ved_s[j] as usize];
            let v_проф = зажать((1.0 - проф[стр + j] as f64) - k2, 0.0, 1.0) as f32;
            тём_в[j] = (k0 as f32 * v_скр) + (k1 as f32 * v_проф);
            вес_в[j] = (pow(мас[стр + j] as f64, веса1) * pow(вид[стр + j] as f64, 1.0 - веса1)) as f32;
        }
        let mut ч = 0f64;
        let mut с = 0f64;
        for j in 0..nm {
            ч += тём_в[j] as f64 * вес_в[j] as f64;
            с += вес_в[j] as f64;
        }
        let среднее = (ч / максимум(с, 1e-9)) as f32;
        for j in 0..nm {
            let сдвиг = (-недомес * зажать(тём_в[j] as f64 - среднее as f64, -k3, k3)) as f32;
            let база = (стр + j) * 3;
            for c in 0..3 {
                *out.add(база + c) = (exp(сдвиг as f64 * k4s[c] as f64)) as f32;
            }
        }
    }
}

// ─────────────────────────────────────────────── vmeshat_f32
/// Колбэки не нужны: K/S считается в Rust (элементные операции + матрицы 12×3).
#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub unsafe extern "C" fn vmeshat_f32(
    v: *const f32,
    вм: *const f32,
    ц_нов: *const f32,
    cо: *const f32,
    h: usize,
    w: usize,
    eps: f64,
    m: *mut f32,
    цвет: *mut f32,
    полос: usize,
    базис: *const f32,
    обратно: *const f32,
    пол: f64,
    потолок: f64,
    рассеяние: f64,
) -> i32 {
    let n = h * w;
    let два = 2 * полос;
    let (пол, потолок, рассеяние) = (пол as f32, потолок as f32, рассеяние as f32);

    if вм.is_null() {
        for i in 0..n {
            *m.add(i) = *v.add(i);
        }
        for i in 0..n * 3 {
            *цвет.add(i) = *ц_нов.add(i);
        }
        return 0;
    }
    for i in 0..n {
        *m.add(i) = *v.add(i) + *вм.add(i);
    }
    for i in 0..n * 3 {
        *цвет.add(i) = *ц_нов.add(i);
    }

    let mut индексы = Vec::new();
    for i in 0..n {
        if *вм.add(i) > 1e-5 {
            индексы.push(i);
        }
    }
    let ns = индексы.len();
    if ns == 0 {
        return 0;
    }

    let mut вкс_с = vec![0f32; ns * два];
    let mut вкс_н = vec![0f32; ns * два];
    {
        let mut цм = vec![0f32; ns * 3];
        for (k, &i) in индексы.iter().enumerate() {
            for j in 0..3 {
                цм[k * 3 + j] = *cо.add(i * 3 + j);
            }
        }
        в_кс_f32(цм.as_ptr(), ns, полос, базис, пол, потолок, рассеяние, вкс_с.as_mut_ptr());
    }
    {
        let mut цм = vec![0f32; ns * 3];
        for (k, &i) in индексы.iter().enumerate() {
            for j in 0..3 {
                цм[k * 3 + j] = *ц_нов.add(i * 3 + j);
            }
        }
        в_кс_f32(цм.as_ptr(), ns, полос, базис, пол, потолок, рассеяние, вкс_н.as_mut_ptr());
    }

    // смесь: в_кс(Cо)·(1−доля) + в_кс(ц_нов)·доля; доля = V/(M+eps)
    let eps = eps as f32;
    let mut смесь = vec![0f32; ns * два];
    for (k, &i) in индексы.iter().enumerate() {
        let d = *v.add(i) / (*m.add(i) + eps);
        let од = 1.0 - d;
        for c in 0..два {
            смесь[k * два + c] = вкс_с[k * два + c] * од + вкс_н[k * два + c] * d;
        }
    }
    let mut rgb = vec![0f32; ns * 3];
    из_кс_f32(смесь.as_ptr(), ns, полос, обратно, пол, потолок, rgb.as_mut_ptr());
    for (k, &i) in индексы.iter().enumerate() {
        for j in 0..3 {
            *цвет.add(i * 3 + j) = rgb[k * 3 + j];
        }
    }
    1
}

// ─────────────────────────────────────────────── разровнять f32
// порт razrownyat.rs: те же проходы (коробки r=8 дважды, `ровно` мягкого, перенос влажности),
// поля f32, скалярные суммы — f64-накопление (побитовость модели np.sum в f32-сценарии не нужна).

const Р8: usize = 8;

/// Сколько f32 нужно временных: 10 полей + разметка `один`/`каналы` (r=8).
#[no_mangle]
pub extern "C" fn razrownyat_scratch_f32(h: usize, w: usize) -> usize {
    let м = (h + 2 * Р8 + 1) * w;
    10 * h * w + 2 * м + 2 * w + 2 * Р8 + 1
}

#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub unsafe extern "C" fn razrownyat_f32(
    h: usize,
    w: usize,
    хо: *const f32,
    во: *const f32,
    схо: *const f32,
    ао: *const f32,
    подв: *const f32,
    трог: *const f32,
    спо: *const f32,
    вол: *const f32,
    вол_ск: f64,
    мастихин: i32,
    чистая: i32,
    ровняет0: f64,
    ровняет1: f64,
    без_цвета: f64,
    от_h: *mut f32,
    от_w: *mut f32,
    от_сх: *mut f32,
    от_с: *mut f32,
    ск: *mut f32,
) -> i32 {
    let n = h * w;
    if n == 0 || спо.is_null() {
        return 1;
    }
    let (хо, во, схо, ао, подв, трог) = (
        std::slice::from_raw_parts(хо, n),
        std::slice::from_raw_parts(во, n),
        std::slice::from_raw_parts(схо, n),
        std::slice::from_raw_parts(ао, n),
        std::slice::from_raw_parts(подв, n),
        std::slice::from_raw_parts(трог, n),
    );
    let спо = std::slice::from_raw_parts(спо, 3 * n);
    let (от_h, от_w, от_сх, от_с) = (
        std::slice::from_raw_parts_mut(от_h, n),
        std::slice::from_raw_parts_mut(от_w, n),
        std::slice::from_raw_parts_mut(от_сх, n),
        std::slice::from_raw_parts_mut(от_с, 3 * n),
    );
    let бск = ск.add(10 * n);
    let ж = |k: usize| std::slice::from_raw_parts_mut(ск.add(k * n), n);

    macro_rules! бок {
        ($src:expr, $вр:expr, $от:expr) => {{
            один::<f32>($src.as_ptr(), $вр.as_mut_ptr(), бск, h, w, Р8);
            один::<f32>($вр.as_ptr(), $от.as_mut_ptr(), бск, h, w, Р8);
        }};
    }

    {
        let (вр, рв) = (ж(5), ж(0));
        один::<f32>(хо.as_ptr(), вр.as_mut_ptr(), бск, h, w, Р8);
        один::<f32>(вр.as_ptr(), рв.as_mut_ptr(), бск, h, w, Р8);
    }
    for p in 0..n {
        ж(1)[p] = ж(0)[p] * if вол.is_null() { вол_ск as f32 } else { *вол.add(p) } - хо[p];
    }

    if мастихин != 0 {
        for p in 0..n {
            ж(2)[p] = 0.95;
            ж(3)[p] = трог[p] * 1.0;
        }
        if чистая != 0 {
            for p in 0..n {
                ж(5)[p] = хо[p] * подв[p];
            }
        }
    } else {
        for p in 0..n {
            ж(5)[p] = хо[p] * подв[p];
        }
        бок!(ж(5), ж(6), ж(4));
        for p in 0..n {
            let (р, в) = (ж(0)[p], ж(4)[p]);
            let в = if р > 0.0 { в / р } else { 0.0 };
            let в = в.min(1.0).max(0.0);
            ж(2)[p] = (ровняет0 + ровняет1 * подв[p] as f64) as f32
                * if ж(1)[p] > 0.0 { в } else { подв[p] };
            ж(3)[p] = трог[p] * if хо[p] > 1e-9 { подв[p] } else { 1.0 };
        }
    }

    for p in 0..n {
        ж(4)[p] = ж(1)[p] * (трог[p] * ж(2)[p]);
    }
    if чистая != 0 {
        if (0..n).any(|p| ж(5)[p] <= 0.0 && ж(4)[p] > 0.0) {
            for p in 0..n {
                ж(2)[p] = if ж(3)[p] > 0.0 { ж(5)[p] } else { 0.0 };
            }
            бок!(ж(2), ж(6), ж(2));
            бок!(ж(5), ж(6), ж(0));
            for p in 0..n {
                let р0 = ж(4)[p];
                if ж(5)[p] <= 0.0 && р0 > 0.0 {
                    ж(4)[p] = р0 * (ж(2)[p] / ж(0)[p].max(1e-12)).min(1.0).max(0.0);
                }
            }
        }
        for p in 0..n {
            if ж(5)[p] <= 0.0 {
                ж(3)[p] = 0.0;
            }
        }
        let к = сумма_f32вf64(ж(4)) / максимум(сумма_f32вf64(ж(3)), 1e-9);
        for p in 0..n {
            ж(4)[p] = (ж(4)[p] as f64 - ж(3)[p] as f64 * к) as f32;
        }
    }

    let mut пришло_есть = false;
    for p in 0..n {
        от_h[p] = хо[p] + ж(4)[p];
        пришло_есть |= ж(4)[p] > 0.0;
    }
    от_w.copy_from_slice(во);
    от_сх.copy_from_slice(схо);
    от_с.copy_from_slice(спо);
    if !пришло_есть {
        return 0;
    }

    for p in 0..n {
        ж(3)[p] = (хо[p] - от_h[p]).max(0.0);
    }
    бок!(ж(3), ж(1), ж(0));
    let всего = сумма_f32вf64(ж(3));
    let (w0, с0) = if всего > 1e-12 {
        for p in 0..n {
            ж(2)[p] = ж(3)[p] * во[p];
        }
        let a = сумма_f32вf64(ж(2));
        for p in 0..n {
            ж(2)[p] = ж(3)[p] * схо[p];
        }
        (a / всего, сумма_f32вf64(ж(2)) / всего)
    } else {
        (1.0, 0.0)
    };
    let порог = (1e-9 * (0..n).map(|p| ж(0)[p] as f64).fold(f64::MIN, f64::max).max(1e-30)) as f32;
    for p in 0..n {
        ж(2)[p] = ж(3)[p] * во[p];
    }
    бок!(ж(2), ж(6), ж(2));
    for p in 0..n {
        ж(5)[p] = if ж(0)[p] > порог { ж(2)[p] / ж(0)[p] } else { w0 as f32 };
    }
    for p in 0..n {
        ж(2)[p] = ж(3)[p] * схо[p];
    }
    бок!(ж(2), ж(6), ж(2));
    for p in 0..n {
        ж(1)[p] = if ж(0)[p] > порог { ж(2)[p] / ж(0)[p] } else { с0 as f32 };
    }
    for p in 0..n {
        ж(4)[p] = хо[p] - ж(3)[p];
        ж(6)[p] = от_h[p].max(1e-12);
    }

    for p in 0..n {
        let y = ж(3)[p];
        for c in 0..3 {
            *ск.add(7 * n + c * n + p) = спо[p * 3 + c] * y;
        }
    }
    let е = |p: usize| ж(0)[p] > порог;
    let гол = |p: usize| от_h[p] > хо[p] && ао[p] <= 1e-6 && е(p);
    let почти_нужно = чистая != 0 && всего > 1e-12;
    let (есть_голо, есть_почти) = (
        (0..n).any(гол),
        почти_нужно && (0..n).any(|p| от_h[p] > хо[p] && ао[p] as f64 <= без_цвета && !гол(p)),
    );
    if есть_голо || есть_почти {
        let mut с1 = [0f64; 3];
        for p in 0..n {
            for c in 0..3 {
                с1[c] += *ск.add(7 * n + c * n + p) as f64;
            }
        }
        каналы::<f32>(ск.add(7 * n), ск.add(7 * n), бск, 3, h, w, Р8);
        каналы::<f32>(ск.add(7 * n), ск.add(7 * n), бск, 3, h, w, Р8);
        let тс = |c: usize, p: usize| *ск.add(7 * n + c * n + p) as f64;
        if есть_голо {
            for p in 0..n {
                if гол(p) {
                    for c in 0..3 {
                        от_с[p * 3 + c] = (тс(c, p) / ж(0)[p] as f64) as f32;
                    }
                }
            }
        }
        if есть_почти {
            for p in 0..n {
                if от_h[p] > хо[p] && ао[p] as f64 <= без_цвета && !гол(p) {
                    for c in 0..3 {
                        от_с[p * 3 + c] = if е(p) {
                            (тс(c, p) / ж(0)[p] as f64) as f32
                        } else {
                            (с1[c] / всего) as f32
                        };
                    }
                }
            }
        }
    }

    for p in 0..n {
        let пр = (от_h[p] - хо[p]).max(0.0);
        if пр > 0.0 {
            let з = ж(6)[p];
            от_w[p] = ((во[p] * ж(4)[p] + ж(5)[p] * пр) / з).min(1.0).max(0.0);
            от_сх[p] = ((схо[p] * ж(4)[p] + ж(1)[p] * пр) / з).min(1.0).max(0.0);
        }
    }
    0
}
// ─────────────────────────────────────────────── ровнять f32 / IIR
// поровну rovnyat.rs: та же логика (своя плёнка, мениск, шов, тройная коробка толщины,
// объём через sum-множитель, сходимость тона, пигмент в шов), но поля f32 и мягкая
// свёртка на выбор: FIR-коробка (rovnyat_f32) или рекурсивная гауссиана (rovnyat_iir_f32).
// Колбэки numpy не нужны: np.sum заменён f64-накоплением по f32-полю (скалярные множители),
// в_кс/из_кс считаются в Rust (элементные + матрицы 12×3).

/// Эквивалентная сигма N проходов коробки радиуса r: σ² = N·((2r+1)²−1)/12.
#[inline]
fn сигма_коробки(проходов: usize, r: usize) -> f32 {
    let к = 2 * r + 1;
    ((проходов as f64) * ((к * к - 1) as f64) / 12.0).sqrt() as f32
}

/// Python round: пол-в-половину в ЧЁТНУЮ.
#[inline]
fn раунд_py(x: f64) -> f64 {
    let f = x.floor();
    let d = x - f;
    if d > 0.5 {
        f + 1.0
    } else if d < 0.5 {
        f
    } else if ((f as i64) & 1) == 0 {
        f
    } else {
        f + 1.0
    }
}

#[inline]
fn кадр_под3(a: &[u8], h: usize, w: usize, поле: usize) -> Option<(usize, usize, usize, usize)> {
    рамка_под(a, h, w, поле).map(|(y0, y1, x0, x1)| (y0, y1.min(h), x0, x1.min(w)))
}

unsafe fn коробка1(иир: bool, src: &[f32], h: usize, w: usize, r: usize, dst: &mut [f32]) {    // одиночная коробка (шов: м_с/м_ч): 2 прохода поля против 4 у IIR — FIR-f32 быстрее.
    let _ = иир;
    let mut с = vec![0f32; crate::scratch_len(h, w, r)];
    один::<f32>(src.as_ptr(), dst.as_mut_ptr(), с.as_mut_ptr(), h, w, r);
}

unsafe fn коробка2(иир: bool, src: &[f32], h: usize, w: usize, r: usize, dst: &mut [f32]) {
    if иир {
        let σ = сигма_коробки(2, r);
        let mut с = vec![0f32; gauss_scratch_len(h, w, σ)];
        gauss_iir_f32(src.as_ptr(), dst.as_mut_ptr(), с.as_mut_ptr(), h, w, σ);
    } else {
        let mut с = vec![0f32; crate::scratch_len(h, w, r)];
        let mut t = vec![0f32; src.len()];
        один::<f32>(src.as_ptr(), t.as_mut_ptr(), с.as_mut_ptr(), h, w, r);
        один::<f32>(t.as_ptr(), dst.as_mut_ptr(), с.as_mut_ptr(), h, w, r);
    }
}

unsafe fn коробка3(иир: bool, src: &[f32], h: usize, w: usize, r: usize, dst: &mut [f32]) {
    if иир {
        let σ = сигма_коробки(3, r);
        let mut с = vec![0f32; gauss_scratch_len(h, w, σ)];
        gauss_iir_f32(src.as_ptr(), dst.as_mut_ptr(), с.as_mut_ptr(), h, w, σ);
    } else {
        let mut с = vec![0f32; crate::scratch_len(h, w, r)];
        три::<f32>(src.as_ptr(), dst.as_mut_ptr(), с.as_mut_ptr(), h, w, r);
    }
}

unsafe fn коробки2_м(иир: bool, src: &[f32], ч: usize, h: usize, w: usize, r: usize, dst: &mut [f32]) {
    // многоканальный box2 (K/S сходимость тона, 24 кс-канала): IIR здесь НЕ выигрывает
    // (замер: IIR 12.4 мс против каналы2-f32 11.0 мс на 24×500×500 r=55) — скользящая
    // сумма стримит по каналам лучше, чем скалярная рекурсия по 8 полосам. Всегда FIR-f32.
    let _ = иир;
    let mut с = vec![0f32; crate::scratch_len(h, w, r)];
    каналы2::<f32>(src.as_ptr(), dst.as_mut_ptr(), с.as_mut_ptr(), ч, h, w, r);
}

unsafe fn коробки_м(иир: bool, src: &[f32], ч: usize, h: usize, w: usize, r: usize, dst: &mut [f32]) {
    // многоканальный box1 (цвет в шов, 3 канала): тот же вывод — FIR-f32.
    let _ = иир;
    let mut с = vec![0f32; crate::scratch_len(h, w, r)];
    каналы::<f32>(src.as_ptr(), dst.as_mut_ptr(), с.as_mut_ptr(), ч, h, w, r);
}

#[allow(clippy::too_many_arguments)]
unsafe fn ровнять_тело(
    иир: bool,    v: *const f32,
    v2: *mut f32,
    color: *mut f32,
    h: usize,
    w: usize,
    ширина: f64,
    доля: f64,
    тау: f64,
    рядом: *const f32,
    ц_рядом: *const f32,
    трогает: *const f32,
    след: *const f32,
    ушло: *mut f32,
    ровно: f64,
    ровно_щель: f64,
    мениск0: f64,
    мениск1: f64,
    мениск2: f64,
    ровно_тон: f64,
    полос: usize,
    пол: f64,
    потолок: f64,
    рассеяние: f64,
    базис: *const f32,
    обратно: *const f32,
) -> i32 {
    let n = h * w;
    let два = 2 * полос;
    let в = std::slice::from_raw_parts(v, n);
    let (пол, потолок, рассеяние) = (пол as f32, потолок as f32, рассеяние as f32);

    for i in 0..n {
        *v2.add(i) = в[i];
    }
    for i in 0..n {
        *ушло.add(i) = 0.0;
    }

    let r = std::cmp::max(2, раунд_py(ровно * ширина) as usize);
    let mut пп = std::cmp::max(2, раунд_py(ровно_щель * ширина) as usize);

    // --- своя плёнка
    let порог = 0.69 * тау;
    let mut своя = vec![0u8; n];
    for i in 0..n {
        своя[i] = if в[i] as f64 > порог { 1 } else { 0 };
    }
    let mut есть = vec![0u8; n];
    мениск_в(&своя, h, w, 0.5 * пп as f64, &mut есть);

    let rad_holes = if ровно * ширина > мениск1 { ровно * ширина } else { мениск1 };
    let mut holes = vec![0u8; n];
    if дыры_в(&есть, h, w, rad_holes, &mut holes) {
        for i in 0..n {
            if holes[i] != 0 {
                есть[i] = 1;
            }
        }
    }

    // --- лежащая текучая рядом
    let mut чужая: Option<Vec<u8>> = None;
    if !рядом.is_null() && !след.is_null() {
        let mut ч = vec![0u8; n];
        for i in 0..n {
            ч[i] = if *рядом.add(i) as f64 > порог && *след.add(i) as f64 > 0.5 { 1 } else { 0 };
        }
        чужая = Some(ч);
    }

    // --- шов
    let mut щель: Option<Vec<u8>> = None;
    if let Some(ч) = &чужая {
        if ч.iter().any(|x| *x != 0) {
            let mut сл_св = vec![0u8; n];
            let mut сл_ч = vec![0u8; n];
            for i in 0..n {
                сл_св[i] = if *трогает.add(i) as f64 > мениск2 { 1 } else { 0 };
                сл_ч[i] = if *след.add(i) as f64 > мениск2 { 1 } else { 0 };
            }
            let mut ш = vec![0u8; n];
            if шов_в(&своя, ч, &сл_св, &сл_ч, h, w, ширина, &mut ш) {
                щель = Some(ш);
            }
        }
    }
    if let Some(ш) = &щель {
        for i in 0..n {
            if ш[i] != 0 {
                есть[i] = 1;
            }
        }
        let пр = максимум(мениск0 * ширина, мениск1);
        пп = std::cmp::max(пп, пр.ceil() as usize);
    }

    let mut есть_f = vec![0f32; n];
    for i in 0..n {
        есть_f[i] = if есть[i] != 0 { 1.0 } else { 0.0 };
    }

    // --- толщина: три средних по квадрату
    let mut ве = vec![0f32; n];
    for i in 0..n {
        ве[i] = в[i] * есть_f[i];
    }
    {
        let mut б3 = vec![0f32; n];
        коробка3(иир, &есть_f, h, w, r, &mut б3);
        let mut ут = vec![0f32; n];
        коробка3(иир, &ве, h, w, r, &mut ут);
        for i in 0..n {
            let вес = максимум(б3[i] as f64, 1e-6);
            *v2.add(i) = (в[i] as f64
                + (ут[i] as f64 / вес - в[i] as f64) * есть_f[i] as f64 * доля) as f32;
        }
    }

    // объём тот же: масштаб на (V·есть).sum()/(V2·есть).sum()
    let mut q = vec![0f32; n];
    for i in 0..n {
        q[i] = *v2.add(i) * есть_f[i];
    }
    let множитель = (сумма_f32вf64(&ве) / максимум(сумма_f32вf64(&q), 1e-12)) as f32;
    for i in 0..n {
        if есть_f[i] > 0.0 {
            *v2.add(i) = *v2.add(i) * множитель;
        } else {
            *v2.add(i) = в[i];
        }
    }

    // --- шов выравнивается
    if let Some(ш) = &щель {
        let рш = std::cmp::max(r, (2.0 * максимум(мениск0 * ширина, мениск1)).ceil() as usize);
        let (y0, y1, x0, x1) = кадр_под3(ш, h, w, 6 * рш).expect("щель не пуста");
        let hc = y1 - y0;
        let wc = x1 - x0;
        let m = hc * wc;

        let mut е = vec![0f32; m];
        let mut ч = vec![0u8; m];
        let mut старый = vec![0f32; m];
        let mut ш_кадр = vec![0u8; m];
        for y in 0..hc {
            for x in 0..wc {
                let i = y * wc + x;
                let база = (y0 + y) * w + x0 + x;
                е[i] = есть_f[база];
                ч[i] =
                    if чужая.as_ref().unwrap()[база] != 0 && есть_f[база] == 0.0 { 1 } else { 0 };
                старый[i] = *v2.add(база);
                ш_кадр[i] = ш[база];
            }
        }

        let рк = std::cmp::max(1, рш / 2);
        let mut кр = vec![0u8; m];
        круг_в(&ш_кадр, hc, wc, 1.5 * рш as f64, &mut кр);
        let mut кр_f = vec![0f32; m];
        for i in 0..m {
            кр_f[i] = if кр[i] != 0 { 1.0 } else { 0.0 };
        }
        let mut сила = vec![0f32; m];
        коробка3(иир, &кр_f, hc, wc, рк, &mut сила);
        for i in 0..m {
            сила[i] *= if е[i] > 0.0 || ч[i] != 0 { 1.0 } else { 0.0 };
        }

        let mut еч = vec![0f32; m];
        for i in 0..m {
            еч[i] = if е[i] > 0.0 || ч[i] != 0 { 1.0 } else { 0.0 };
        }
        let mut вес_еч = vec![0f32; m];
        коробка3(иир, &еч, hc, wc, рш, &mut вес_еч);
        for i in 0..m {
            вес_еч[i] = максимум(вес_еч[i] as f64, 1e-6) as f32;
        }

        let mut u = vec![0f32; m];
        for y in 0..hc {
            for x in 0..wc {
                let i = y * wc + x;
                let база = (y0 + y) * w + x0 + x;
                u[i] = if е[i] > 0.0 {
                    старый[i]
                } else {
                    *рядом.add(база) * (ч[i] as f32)
                };
            }
        }
        let mut u3 = vec![0f32; m];
        коробка3(иир, &u, hc, wc, рш, &mut u3);
        let mut uн = vec![0f32; m];
        for i in 0..m {
            uн[i] = (u[i] as f64
                + (u3[i] as f64 / вес_еч[i] as f64 - u[i] as f64) * сила[i] as f64 * доля) as f32;
        }
        let mut сила_u = vec![0f32; m];
        for i in 0..m {
            сила_u[i] = сила[i] * u[i];
        }
        let ко = (сумма_f32вf64(&uн) - сумма_f32вf64(&u)) / максимум(сумма_f32вf64(&сила_u), 1e-12);
        for i in 0..m {
            uн[i] = максимум(uн[i] as f64 - сила[i] as f64 * u[i] as f64 * ко, 0.0) as f32;
        }

        for y in 0..hc {
            for x in 0..wc {
                let i = y * wc + x;
                let база = (y0 + y) * w + x0 + x;
                if е[i] > 0.0 {
                    *v2.add(база) = uн[i];
                }
                if ч[i] != 0 {
                    *ушло.add(база) = u[i] - uн[i];
                }
            }
        }
    }

    // --- пигмент сходится к среднему тону
    if есть.iter().any(|x| *x != 0) {
        let рц = std::cmp::max(r, раунд_py(ровно_тон * ширина) as usize);
        let (y0, y1, x0, x1) = кадр_под3(&есть, h, w, рц).expect("есть не пуст");
        let hc = y1 - y0;
        let wc = x1 - x0;
        let m = hc * wc;

        let mut где = vec![0u8; m];
        let mut вес_ц = vec![0f32; m];
        let mut индексы = Vec::new();
        for y in 0..hc {
            for x in 0..wc {
                let i = y * wc + x;
                let база = (y0 + y) * w + x0 + x;
                где[i] = if есть_f[база] > 0.0 { 1 } else { 0 };
                вес_ц[i] = в[база] * есть_f[база];
                if где[i] != 0 {
                    индексы.push(i);
                }
            }
        }
        let ng = индексы.len();

        let mut цв_массив = vec![0f32; ng * 3];
        for (k, &i) in индексы.iter().enumerate() {
            let база = (y0 + i / wc) * w + x0 + i % wc;
            for j in 0..3 {
                цв_массив[k * 3 + j] = *color.add(база * 3 + j);
            }
        }
        let mut кс_массив = vec![0f32; ng * два];
        в_кс_f32(
            цв_массив.as_ptr(),
            ng,
            полос,
            базис,
            пол,
            потолок,
            рассеяние,
            кс_массив.as_mut_ptr(),
        );

        let mut кс = vec![0f32; два * m];
        for (k, &i) in индексы.iter().enumerate() {
            for c in 0..два {
                кс[c * m + i] = кс_массив[k * два + c] * вес_ц[i];
            }
        }
        let mut кс_кв = vec![0f32; два * m];
        коробки2_м(иир, &кс, два, hc, wc, рц, &mut кс_кв);
        let mut вес_кв = vec![0f32; m];
        коробка2(иир, &вес_ц, hc, wc, рц, &mut вес_кв);

        let mut q_массив = vec![0f32; ng * два];
        for (k, &i) in индексы.iter().enumerate() {
            let знаменатель = максимум(вес_кв[i] as f64, 1e-9);
            for c in 0..два {
                q_массив[k * два + c] = (кс_кв[c * m + i] as f64 / знаменатель) as f32;
            }
        }
        let mut ц_массив = vec![0f32; ng * 3];
        из_кс_f32(q_массив.as_ptr(), ng, полос, обратно, пол, потолок, ц_массив.as_mut_ptr());

        for (k, &i) in индексы.iter().enumerate() {
            let y = i / wc;
            let x = i % wc;
            let база = (y0 + y) * w + x0 + x;
            let осталось = в[база] as f64 * (1.0 - доля);
            let пришло = максимум(*v2.add(база) as f64 - осталось, 0.0);
            let ден = максимум(осталось + пришло, 1e-12);
            for j in 0..3 {
                let своё = *color.add(база * 3 + j) as f64;
                *color.add(база * 3 + j) =
                    ((своё * осталось + ц_массив[k * 3 + j] as f64 * пришло) / ден) as f32;
            }
        }

        // --- пигмент в шов: с обоих берегов своей краской
        if let Some(ш) = &щель {
            let (y0, y1, x0, x1) = кадр_под3(ш, h, w, пп).expect("щель не пуста");
            let hc2 = y1 - y0;
            let wc2 = x1 - x0;
            let m2 = hc2 * wc2;

            let mut в_с = vec![0f32; m2];
            let mut в_ч = vec![0f32; m2];
            let mut инд_ш = Vec::new();
            for y in 0..hc2 {
                for x in 0..wc2 {
                    let i = y * wc2 + x;
                    let база = (y0 + y) * w + x0 + x;
                    в_с[i] = *v2.add(база) * (своя[база] as f32);
                    в_ч[i] = *рядом.add(база) * (чужая.as_ref().unwrap()[база] as f32);
                    if ш[база] != 0 {
                        инд_ш.push(i);
                    }
                }
            }
            let ns = инд_ш.len();
            let mut м_с = vec![0f32; m2];
            коробка1(иир, &в_с, hc2, wc2, пп, &mut м_с);
            let mut м_ч = vec![0f32; m2];
            коробка1(иир, &в_ч, hc2, wc2, пп, &mut м_ч);

            let mut цс3 = vec![0f32; 3 * m2];
            let mut цч3 = vec![0f32; 3 * m2];
            for y in 0..hc2 {
                for x in 0..wc2 {
                    let i = y * wc2 + x;
                    let база = (y0 + y) * w + x0 + x;
                    for j in 0..3 {
                        цс3[j * m2 + i] = *color.add(база * 3 + j) * в_с[i];
                        цч3[j * m2 + i] = *ц_рядом.add(база * 3 + j) * в_ч[i];
                    }
                }
            }
            let mut бцс = vec![0f32; 3 * m2];
            коробки_м(иир, &цс3, 3, hc2, wc2, пп, &mut бцс);
            let mut бцч = vec![0f32; 3 * m2];
            коробки_м(иир, &цч3, 3, hc2, wc2, пп, &mut бцч);

            let mut цс_массив = vec![0f32; ns * 3];
            let mut цч_массив = vec![0f32; ns * 3];
            for (k, &i) in инд_ш.iter().enumerate() {
                for j in 0..3 {
                    цс_массив[k * 3 + j] =
                        (бцс[j * m2 + i] as f64 / максимум(м_с[i] as f64, 1e-9)) as f32;
                    цч_массив[k * 3 + j] =
                        (бцч[j * m2 + i] as f64 / максимум(м_ч[i] as f64, 1e-9)) as f32;
                }
            }
            let mut вкс_с = vec![0f32; ns * два];
            let mut вкс_ч = vec![0f32; ns * два];
            в_кс_f32(
                цс_массив.as_ptr(),
                ns,
                полос,
                базис,
                пол,
                потолок,
                рассеяние,
                вкс_с.as_mut_ptr(),
            );
            в_кс_f32(
                цч_массив.as_ptr(),
                ns,
                полос,
                базис,
                пол,
                потолок,
                рассеяние,
                вкс_ч.as_mut_ptr(),
            );
            let mut смесь_массив = vec![0f32; ns * два];
            for (k, &i) in инд_ш.iter().enumerate() {
                let ден = максимум(м_с[i] as f64 + м_ч[i] as f64, 1e-9);
                for c in 0..два {
                    смесь_массив[k * два + c] = ((вкс_с[k * два + c] as f64 * м_с[i] as f64
                        + вкс_ч[k * два + c] as f64 * м_ч[i] as f64)
                        / ден) as f32;
                }
            }
            let mut rgb_массив = vec![0f32; ns * 3];
            из_кс_f32(
                смесь_массив.as_ptr(),
                ns,
                полос,
                обратно,
                пол,
                потолок,
                rgb_массив.as_mut_ptr(),
            );
            for (k, &i) in инд_ш.iter().enumerate() {
                let y = i / wc2;
                let x = i % wc2;
                let база = (y0 + y) * w + x0 + x;
                for j in 0..3 {
                    *color.add(база * 3 + j) = rgb_массив[k * 3 + j];
                }
            }
        }
    }

    if щель.is_some() { 1 } else { 0 }
}

/// П15-отладка: одиночная f32-коробка напрямую.
#[no_mangle]
pub unsafe extern "C" fn dbg_box1_f32(src: *const f32, dst: *mut f32, h: usize, w: usize, r: usize) {
    crate::один::<f32>(src, dst, vec![0f32; crate::scratch_len(h, w, r)].as_mut_ptr(), h, w, r);
}

/// П15-стенд: многоканальный box2 f32 (24 кс-канала `ровнять`) слитым проходом —
/// сверка FIR-f32 против IIR на ТОМ ЖЕ операторе.
#[no_mangle]
pub unsafe extern "C" fn dbg_box2ch_f32(
    src: *const f32,
    dst: *mut f32,
    sc: *mut f32,
    ч: usize,
    h: usize,
    w: usize,
    r: usize,
) {
    crate::каналы2::<f32>(src, dst, sc, ч, h, w, r);
}

/// `ровнять` f32 с FIR-коробками (рычаг 1).
#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub unsafe extern "C" fn rovnyat_f32(
    v: *const f32,
    v2: *mut f32,
    color: *mut f32,
    h: usize,
    w: usize,
    ширина: f64,
    доля: f64,
    тау: f64,
    рядом: *const f32,
    ц_рядом: *const f32,
    трогает: *const f32,
    след: *const f32,
    ушло: *mut f32,
    ровно: f64,
    ровно_щель: f64,
    мениск0: f64,
    мениск1: f64,
    мениск2: f64,
    ровно_тон: f64,
    полос: usize,
    пол: f64,
    потолок: f64,
    рассеяние: f64,
    базис: *const f32,
    обратно: *const f32,
) -> i32 {
    ровнять_тело(
        false, v, v2, color, h, w, ширина, доля, тау, рядом, ц_рядом, трогает, след, ушло, ровно,
        ровно_щель, мениск0, мениск1, мениск2, ровно_тон, полос, пол, потолок, рассеяние, базис,
        обратно,
    )
}

/// `ровнять` f32 с рекурсивной гауссианой вместо FIR-коробок (рычаг 2).
#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub unsafe extern "C" fn rovnyat_iir_f32(
    v: *const f32,
    v2: *mut f32,
    color: *mut f32,
    h: usize,
    w: usize,
    ширина: f64,
    доля: f64,
    тау: f64,
    рядом: *const f32,
    ц_рядом: *const f32,
    трогает: *const f32,
    след: *const f32,
    ушло: *mut f32,
    ровно: f64,
    ровно_щель: f64,
    мениск0: f64,
    мениск1: f64,
    мениск2: f64,
    ровно_тон: f64,
    полос: usize,
    пол: f64,
    потолок: f64,
    рассеяние: f64,
    базис: *const f32,
    обратно: *const f32,
) -> i32 {
    ровнять_тело(
        true, v, v2, color, h, w, ширина, доля, тау, рядом, ц_рядом, трогает, след, ушло, ровно,
        ровно_щель, мениск0, мениск1, мениск2, ровно_тон, полос, пол, потолок, рассеяние, базис,
        обратно,
    )
}

