// kistbox — эксперимент: что даёт Rust на горячих свёртках движка «Кисть».
//
// Что именно считает движок (`кисть/укладка.py`), по профилю листа 1400 px (147 с):
//   `_коробка(a, r)`      — среднее по квадрату (2r+1)² накопленными суммами, за краем ноль;
//                           `_ровнять` зовёт её ТРИЖДЫ подряд            → 33,3 с (19 % времени);
//   `_коробка_цвет(a, r)` — то же для поля (каналы, H, W); зовётся ДВАЖДЫ → 21,1 с (12 %).
//
// Числа движка: p — массив с нулевой подкладкой (r+1 строк/столбцов с начала, r с конца),
// c = накопленная сумма, ответ (c[i+k] - c[i]) / k, k = 2r+1, деление ПОСЛЕ разности.
// Накопление — обычная последовательная сумма тем же типом, что и поле, поэтому Rust с тем же
// порядком операций обязан дать побитово тот же результат. Бенчмарк так и проверяет
// (np.array_equal, а не «по допуску»).
//
// ВАЖНОЕ, что показал замер: на реальном листе `_ровнять` и `_коробка_цвет` работают в float64
// (поле V float32, но `есть * 1.0` и K/S-массивы — float64). Поэтому ядро написано обобщённо и
// есть варианты и для f32, и для f64: f64 — «как сейчас, только Rust», f32 — сценарий
// «перевести выравнивание в float32» (вдвое меньше гонять по памяти).
//
//   box_one_*       — один проход `_коробка` (проверка побитовости);
//   box_triple_*    — три прохода `_ровнять` одним вызовом, без аллокаций на проход;
//   box_channels2_* — `_коробка_цвет` дважды (поле каналов);
//   box_triple_f64acc — f32-поля с накоплением в f64: «память как в f32, точность накопления как
//                     в f64» — промежуточный сценарий.
//
// Внешних crates нет: только std, cdylib, вызов из Python через ctypes.

use std::ops::{AddAssign, Div, Sub};

mod approx;                                   // П15: f32-варианты плотных ядер + IIR-ровнять
mod contact;                                     // весь цикл контактов мазка одним вызовом
mod gauss;                                       // П15: рекурсивная гауссиана (f32) вместо FIR-коробок
mod stroke_tail;                                  // хвост мазка (этап 7): `_валик_бока` и каркас кадра
mod stroke_run;                                // П10: окно по рамке следа + разреженный сплот (`stroke_splat_run_f64`)
mod prosvet;                                 // хвост мазка, стадия A-1: `Просвет.__init__`/`открыть`
mod razrownyat;                                // хвост мазка, стадия A-2: `укладка._разровнять` целиком
mod cvet;                                      // хвост мазка, стадия A-3a: цвет по гребням (2761–2763)
mod ton;                                       // тон_борозды (этап 5)
mod spolsh;                                     // _сплошь (этап 4)
mod plenka;                                     // срастание.Струи.в_плёнку (этап 3)
mod vmeshat;                                    // _вмешать (этап 4)
mod noise;                                      // _шум на RNG (этап 5)
mod par;                                       // нити в ядрах (этап 8): blur121/splat9
mod rovnyat;                                    // _ровнять целиком (этап 2)
mod masks;                                       // маски плёнки: _рамка/_круг/_разлить/_мениск/_дыры/_шов
mod rng;                                         // numpy-совместимый PCG64 + SeedSequence
mod ziggurat_tables;                             // таблицы зиккурата numpy для rng
mod probe_mm;                                    // проба порядка `@` numpy (BLAS dgemm) — сверка
mod median;                                      // «делаем по порядку», шаг 1: медиана 9×9 (41-й) по u16 R+G+B

/// Минимум арифметики, нужный ядру: f32 и f64 подходят оба.
trait Скаляр: Copy + Default + AddAssign + Sub<Output = Self> + Div<Output = Self> + From<f32> {
    const НОЛЬ: Self;
}
impl Скаляр for f32 {
    const НОЛЬ: f32 = 0.0;
}
impl Скаляр for f64 {
    const НОЛЬ: f64 = 0.0;
}

/// Ячеек под временный буфер (того же типа, что поле) для кадра h×w с радиусом r.
#[no_mangle]
pub extern "C" fn scratch_len(h: usize, w: usize, r: usize) -> usize {
    2 * ((h + 2 * r + 1) * w) + 4 * w + 4 * r + 64
}

#[inline]
unsafe fn вертикаль<T: Скаляр>(src: &[T], out: &mut [T], акк: &mut [T], h: usize, w: usize, r: usize) {
    for a in акк.iter_mut() {
        *a = T::НОЛЬ;
    }
    for i in 0..h + 2 * r + 1 {
        let строка = i.wrapping_sub(r + 1);
        let пишем = &mut out[i * w..i * w + w];
        if строка < h {
            let читаем = &src[строка * w..строка * w + w];
            for x in 0..w {
                акк[x] += читаем[x];
                пишем[x] = акк[x];
            }
        } else {
            for x in 0..w {
                пишем[x] = акк[x];
            }
        }
    }
}

/// Разность по вертикали на месте: a[i] = (a[i+k] - a[i]) / k, в порядке i = 0, 1, …
#[inline]
unsafe fn разность_вер<T: Скаляр>(a: &mut [T], h: usize, w: usize, r: usize) {
    let к = T::from((2 * r + 1) as f32);
    for i in 0..h {
        let x0 = i * w;
        let y0 = (i + 2 * r + 1) * w;
        for x in 0..w {
            a[x0 + x] = a[y0 + x] - a[x0 + x];
            a[x0 + x] = a[x0 + x] / к;
        }
    }
}

#[inline]
unsafe fn горизонталь<T: Скаляр>(mid: &[T], dst: &mut [T], стр: &mut [T], h: usize, w: usize, r: usize) {
    let n = w + 2 * r + 1;
    let к = T::from((2 * r + 1) as f32);
    for y in 0..h {
        let s = &mid[y * w..y * w + w];
        let mut акк = T::НОЛЬ;
        for j in 0..n {
            let x = j.wrapping_sub(r + 1);
            if x < w {
                акк += s[x];
            }
            стр[j] = акк;
        }
        let d = &mut dst[y * w..y * w + w];
        for x in 0..w {
            d[x] = (стр[x + 2 * r + 1] - стр[x]) / к;
        }
    }
}

/// Накопление в f64 поверх полей f32 (промежуточный сценарий: память f32, точность f64).
#[inline]
unsafe fn вертикаль_f64(src: &[f32], out: &mut [f32], акк: &mut [f64], h: usize, w: usize, r: usize) {
    for a in акк.iter_mut() {
        *a = 0.0;
    }
    for i in 0..h + 2 * r + 1 {
        let строка = i.wrapping_sub(r + 1);
        let пишем = &mut out[i * w..i * w + w];
        if строка < h {
            let читаем = &src[строка * w..строка * w + w];
            for x in 0..w {
                акк[x] += читаем[x] as f64;
                пишем[x] = акк[x] as f32;
            }
        } else {
            for x in 0..w {
                пишем[x] = акк[x] as f32;
            }
        }
    }
}

#[inline]
unsafe fn горизонталь_f64(mid: &[f32], dst: &mut [f32], стр: &mut [f64], h: usize, w: usize, r: usize) {
    let n = w + 2 * r + 1;
    let к = (2 * r + 1) as f64;
    for y in 0..h {
        let s = &mid[y * w..y * w + w];
        let mut акк = 0f64;
        for j in 0..n {
            let x = j.wrapping_sub(r + 1);
            if x < w {
                акк += s[x] as f64;
            }
            стр[j] = акк;
        }
        let d = &mut dst[y * w..y * w + w];
        for x in 0..w {
            d[x] = ((стр[x + 2 * r + 1] - стр[x]) / к) as f32;
        }
    }
}

/// Разметка буфера вызывающего: [a: м][b: м][строка: w+2r+1][накопитель: w].
/// Методы берут `&self` и отдают `&mut`-срезы по сырым указателям: области не пересекаются.
struct Буфер<T> {
    м: usize,
    w: usize,
    r: usize,
    sc: *mut T,
}

impl<T: Скаляр> Буфер<T> {
    #[inline]
    unsafe fn a(&self) -> &mut [T] {
        std::slice::from_raw_parts_mut(self.sc, self.м)
    }
    #[inline]
    unsafe fn b(&self) -> &mut [T] {
        std::slice::from_raw_parts_mut(self.sc.add(self.м), self.м)
    }
    #[inline]
    unsafe fn стр(&self) -> &mut [T] {
        std::slice::from_raw_parts_mut(self.sc.add(2 * self.м), self.w + 2 * self.r + 1)
    }
    #[inline]
    unsafe fn акк(&self) -> &mut [T] {
        std::slice::from_raw_parts_mut(self.sc.add(2 * self.м + self.w + 2 * self.r + 1), self.w)
    }
}

/// Один проход `_коробка`.
pub(crate) unsafe fn один<T: Скаляр>(src: *const T, dst: *mut T, sc: *mut T, h: usize, w: usize, r: usize) {
    let буф = Буфер::<T> { м: (h + 2 * r + 1) * w, w, r, sc };
    let src = std::slice::from_raw_parts(src, h * w);
    let dst = std::slice::from_raw_parts_mut(dst, h * w);
    вертикаль(src, буф.a(), буф.акк(), h, w, r);
    разность_вер(буф.a(), h, w, r);
    горизонталь(буф.a(), dst, буф.стр(), h, w, r);
}

/// Три прохода, как `_ровнять`.
pub(crate) unsafe fn три<T: Скаляр>(src: *const T, dst: *mut T, sc: *mut T, h: usize, w: usize, r: usize) {
    let буф = Буфер::<T> { м: (h + 2 * r + 1) * w, w, r, sc };
    let src = std::slice::from_raw_parts(src, h * w);
    let dst = std::slice::from_raw_parts_mut(dst, h * w);
    for шаг in 0..3 {
        if шаг == 0 {
            вертикаль(src, буф.a(), буф.акк(), h, w, r);
        } else {
            вертикаль(буф.b(), буф.a(), буф.акк(), h, w, r);
        }
        разность_вер(буф.a(), h, w, r);
        if шаг == 2 {
            горизонталь(буф.a(), dst, буф.стр(), h, w, r);
        } else {
            горизонталь(буф.a(), буф.b(), буф.стр(), h, w, r);
        }
    }
}

/// Один проход `_коробка_цвет` — ровно то, что делает функция движка (её зовут вложенно дважды).
pub(crate) unsafe fn каналы<T: Скаляр>(
    src: *const T,
    dst: *mut T,
    sc: *mut T,
    c: usize,
    h: usize,
    w: usize,
    r: usize,
) {
    let буф = Буфер::<T> { м: (h + 2 * r + 1) * w, w, r, sc };
    let размер = h * w;
    for канал in 0..c {
        вертикаль(std::slice::from_raw_parts(src.add(канал * размер), размер),
                  буф.a(), буф.акк(), h, w, r);
        разность_вер(буф.a(), h, w, r);
        let d = std::slice::from_raw_parts_mut(dst.add(канал * размер), размер);
        горизонталь(буф.a(), d, буф.стр(), h, w, r);
    }
}

/// `_коробка_цвет` дважды: поле (c, h, w).
pub(crate) unsafe fn каналы2<T: Скаляр>(
    src: *const T,
    dst: *mut T,
    sc: *mut T,
    c: usize,
    h: usize,
    w: usize,
    r: usize,
) {
    let буф = Буфер::<T> { м: (h + 2 * r + 1) * w, w, r, sc };
    let размер = h * w;
    for проход in 0..2 {
        for ch in 0..c {
            if проход == 0 {
                вертикаль(std::slice::from_raw_parts(src.add(ch * размер), размер),
                          буф.a(), буф.акк(), h, w, r);
            } else {
                вертикаль(std::slice::from_raw_parts(dst.add(ch * размер), размер),
                          буф.a(), буф.акк(), h, w, r);
            }
            разность_вер(буф.a(), h, w, r);
            let d = std::slice::from_raw_parts_mut(dst.add(ch * размер), размер);
            горизонталь(буф.a(), d, буф.стр(), h, w, r);
        }
    }
}

macro_rules! экспорт {
    ($т:ty, $один:ident, $три:ident, $каналы:ident, $каналы2:ident) => {
        #[no_mangle]
        pub unsafe extern "C" fn $один(s: *const $т, d: *mut $т, c: *mut $т, h: usize, w: usize, r: usize) {
            один(s, d, c, h, w, r)
        }
        #[no_mangle]
        pub unsafe extern "C" fn $три(s: *const $т, d: *mut $т, c: *mut $т, h: usize, w: usize, r: usize) {
            три(s, d, c, h, w, r)
        }
        #[no_mangle]
        pub unsafe extern "C" fn $каналы(
            s: *const $т, d: *mut $т, c: *mut $т, ch: usize, h: usize, w: usize, r: usize,
        ) {
            каналы(s, d, c, ch, h, w, r)
        }
        #[no_mangle]
        pub unsafe extern "C" fn $каналы2(
            s: *const $т, d: *mut $т, c: *mut $т, ch: usize, h: usize, w: usize, r: usize,
        ) {
            каналы2(s, d, c, ch, h, w, r)
        }
    };
}

экспорт! { f32, box_one_f32, box_triple_f32, box_channels_f32, box_channels2_f32 }
экспорт! { f64, box_one_f64, box_triple_f64, box_channels_f64, box_channels2_f64 }

/// Три прохода над f32-полями с накоплением в f64 (скреч — f32, хвост читается как f64).
#[no_mangle]
pub unsafe extern "C" fn box_triple_f64acc(
    src: *const f32,
    dst: *mut f32,
    sc: *mut f32,
    h: usize,
    w: usize,
    r: usize,
) {
    let буф = Буфер::<f32> { м: (h + 2 * r + 1) * w, w, r, sc };
    let src = std::slice::from_raw_parts(src, h * w);
    let dst = std::slice::from_raw_parts_mut(dst, h * w);
    for шаг in 0..3 {
        let акк: &mut [f64] = std::slice::from_raw_parts_mut(
            буф.sc.add(2 * буф.м + 2 * (буф.w + 2 * буф.r + 1)) as *mut f64,
            буф.w,
        );
        if шаг == 0 {
            вертикаль_f64(src, буф.a(), акк, h, w, r);
        } else {
            вертикаль_f64(буф.b(), буф.a(), акк, h, w, r);
        }
        разность_вер(буф.a(), h, w, r);
        let стр: &mut [f64] = std::slice::from_raw_parts_mut(
            буф.sc.add(2 * буф.м) as *mut f64,
            буф.w + 2 * буф.r + 1,
        );
        if шаг == 2 {
            горизонталь_f64(буф.a(), dst, стр, h, w, r);
        } else {
            горизонталь_f64(буф.a(), буф.b(), стр, h, w, r);
        }
    }
}

/// Сколько ядер дать ядру. 0 = все доступные.
static ЯДРА: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);

#[no_mangle]
pub extern "C" fn set_threads(n: usize) {
    ЯДРА.store(n, std::sync::atomic::Ordering::Relaxed);
}

fn нити() -> usize {
    let z = ЯДРА.load(std::sync::atomic::Ordering::Relaxed);
    if z > 0 {
        return z;
    }
    std::thread::available_parallelism().map(|n| n.get()).unwrap_or(1)
}

/// `_коробка_цвет` дважды, но каналы считаются нитями: каналы независимы полностью,
/// это самый простой и самый большой остаточный резерв (у движка их 24).
unsafe fn каналы2_par(
    src: *const f64,
    dst: *mut f64,
    c: usize,
    h: usize,
    w: usize,
    r: usize,
    ядра: usize,
) {
    use std::thread;
    if ядра < 2 || c < 2 {
        let sc = vec![0f64; scratch_len(h, w, r)];
        let mut sc = sc;
        каналы2(src, dst, sc.as_mut_ptr(), c, h, w, r);
        return;
    }
    let sc: Vec<Vec<f64>> = (0..ядра)
        .map(|_| vec![0f64; scratch_len(h, w, r)])
        .collect();
    let размер = h * w;
    let границы: Vec<(usize, usize)> = (0..ядра)
        .map(|i| (c * i / ядра, c * (i + 1) / ядра))
        .filter(|(a, b)| b > a)
        .collect();
    let (src, dst, sc) = (src as usize, dst as usize, &sc);
    thread::scope(|поле| {
        for (ни, (канал_а, канал_б)) in границы.into_iter().enumerate() {
            let скреч = sc[ни].as_ptr() as usize;
            поле.spawn(move || {
                let sc = скреч as *mut f64;
                let буф = Буфер::<f64> { м: (h + 2 * r + 1) * w, w, r, sc };
                for проход in 0..2 {
                    for канал in канал_а..канал_б {
                        let s = (src as *const f64).add(канал * размер);
                        let d = (dst as *mut f64).add(канал * размер);
                        if проход == 0 {
                            вертикаль(std::slice::from_raw_parts(s, размер),
                                      буф.a(), буф.акк(), h, w, r);
                        } else {
                            вертикаль(std::slice::from_raw_parts(d, размер),
                                      буф.a(), буф.акк(), h, w, r);
                        }
                        разность_вер(буф.a(), h, w, r);
                        горизонталь(буф.a(),
                                   std::slice::from_raw_parts_mut(d, размер),
                                   буф.стр(), h, w, r);
                    }
                }
            });
        }
    });
}

#[no_mangle]
pub unsafe extern "C" fn box_channels2_par_f64(
    src: *const f64,
    dst: *mut f64,
    _sc: *mut f64,
    c: usize,
    h: usize,
    w: usize,
    r: usize,
) {
    каналы2_par(src, dst, c, h, w, r, нити());
}

/// Сколько ячеек нужно под `splat9`: сетка вдвое мельче (2bw × 2bh) на `k` полей.
#[no_mangle]
pub extern "C" fn splat_scratch_len(bw: usize, bh: usize, k: usize) -> usize {
    4 * bw * bh * k
}

/// `_брызги_разом` (укладка.py): разложить отсчёты ядром 3×3 (квадратичный B-сплайн) на сетку вдвое
/// мельче и сложить 2×2, сразу для `k` полей.
///
/// Порядок сумм — ровно как у scipy `csc_matvecs` в оригинале: по отсчётам в их порядке, внутри
/// отсчёта по девяти соседям (строки ядра, потом столбцы), и только внутри складывается по полям.
/// Поэтому ответ побитово тот же, что у numpy; проверка — `_разом()` в движке (Rust против
/// `np.bincount`) и `np.array_equal` на реальных вызовах.
///
/// `wei` — (n, k) в C-порядке (отсчёт × поле), `out` — k полей (bh, bw) подряд.
/// Возвращает число отсчётов, попавших внутрь сетки.
#[no_mangle]
pub unsafe extern "C" fn splat9_f64(
    xs: *const f64,
    ys: *const f64,
    n: usize,
    bw: usize,
    bh: usize,
    wei: *const f64,
    k: usize,
    out: *mut f64,
    sc: *mut f64,
) -> usize {
    let fw = 2 * bw;
    let fh = 2 * bh;
    let м = fw * fh;
    // Скреч обнуляется целиком, как `np.zeros((M, K))` в оригинале.
    std::ptr::write_bytes(sc, 0, м * k);

    let fw_i = fw as isize;
    let fwi = fw as f64;
    let fhi = fh as f64;
    // Соседи в том же порядке, что `сдвиги`: (−1,−1), (−1,0), (−1,1), (0,−1), (0,0), …
    let сдвиги: [isize; 9] = [
        -fw_i - 1, -fw_i, -fw_i + 1,
        -1, 0, 1,
        fw_i - 1, fw_i, fw_i + 1,
    ];

    let mut годных = 0usize;
    for i in 0..n {
        let xr = *xs.add(i) * 2.0 - 0.5;
        let yr = *ys.add(i) * 2.0 - 0.5;
        let rx = xr.round_ties_even();
        let ry = yr.round_ties_even();
        // `np.rint(...).astype(np.intp)`, затем `1 <= ix < fw-1` и то же по y.
        if !(rx >= 1.0 && rx < fwi - 1.0 && ry >= 1.0 && ry < fhi - 1.0) {
            continue;
        }
        годных += 1;
        let ix = rx as isize;
        let iy = ry as isize;
        let fx = xr - rx;
        let fy = yr - ry;
        // Квадратичный B-сплайн, как в `_годные_отсчёты`: `(0.5-fx)**2` в numpy — это x*x
        // (npy_pow особый случай для степени 2), поэтому пишем умножением, а не powi.
        let dx0 = 0.5 - fx;
        let dx2 = 0.5 + fx;
        let wx = [0.5 * dx0 * dx0, 0.75 - fx * fx, 0.5 * dx2 * dx2];
        let dy0 = 0.5 - fy;
        let dy2 = 0.5 + fy;
        let wy = [0.5 * dy0 * dy0, 0.75 - fy * fy, 0.5 * dy2 * dy2];
        let база = iy * fw_i + ix;
        let w = std::slice::from_raw_parts(wei.add(i * k), k);
        for a in 0..3 {
            for b in 0..3 {
                let m = (база + сдвиги[3 * a + b]) as usize;
                let val = wy[a] * wx[b];
                let ячейка = std::slice::from_raw_parts_mut(sc.add(m * k), k);
                for c in 0..k {
                    ячейка[c] += val * w[c];
                }
            }
        }
    }

    // `(g[:, 0, :, 0] + g[:, 0, :, 1]) + (g[:, 1, :, 0] + g[:, 1, :, 1])` — тот же порядок пар.
    let размер = bw * bh;
    for y in 0..bh {
        let с00 = (2 * y) * fw + 0;
        let с10 = (2 * y + 1) * fw;
        for x in 0..bw {
            let i00 = (с00 + 2 * x) * k;
            let i01 = (с00 + 2 * x + 1) * k;
            let i10 = (с10 + 2 * x) * k;
            let i11 = (с10 + 2 * x + 1) * k;
            for c in 0..k {
                let a = *sc.add(i00 + c);
                let b = *sc.add(i01 + c);
                let d = *sc.add(i10 + c);
                let e = *sc.add(i11 + c);
                *out.add(c * размер + y * bw + x) = (a + b) + (d + e);
            }
        }
    }
    годных
}

/// `_размыть(a, раз)` (укладка.py:26): размытие [1 2 1]/4 по обеим осям, за краем ноль.
///
/// Порядок операций оригинала сохранён посимвольно: `b = a*0.5`, затем `b[1:] += a[:-1]*0.25`,
/// `b[:-1] += a[1:]*0.25` (читается из старого `a`), затем `a = b*0.5`, и то же по столбцам уже из
/// `b`. Умножения на 0.5 и 0.25 точны (степени двойки), сложения идут в том же порядке — ответ
/// побитово тот же. `b` и `c` — скреч вызывающего по h*w, `out` с ними не пересекается.
#[no_mangle]
pub unsafe extern "C" fn blur121_f64(
    a: *const f64,
    out: *mut f64,
    b: *mut f64,
    c: *mut f64,
    h: usize,
    w: usize,
    проходов: usize,
) {
    let mut inp = a;
    for _ in 0..проходов {
        for i in 0..h {
            let стр = i * w;
            for x in 0..w {
                *b.add(стр + x) = *inp.add(стр + x) * 0.5;
            }
            if i > 0 {
                let верх = стр - w;
                for x in 0..w {
                    *b.add(стр + x) += *inp.add(верх + x) * 0.25;
                }
            }
            if i + 1 < h {
                let низ = стр + w;
                for x in 0..w {
                    *b.add(стр + x) += *inp.add(низ + x) * 0.25;
                }
            }
        }
        for y in 0..h {
            let стр = y * w;
            for x in 0..w {
                *c.add(стр + x) = *b.add(стр + x) * 0.5;
            }
            for x in 1..w {
                *c.add(стр + x) += *b.add(стр + x - 1) * 0.25;
            }
            for x in 0..w.saturating_sub(1) {
                *c.add(стр + x) += *b.add(стр + x + 1) * 0.25;
            }
        }
        inp = c;
    }
    let н = h * w;
    std::ptr::copy_nonoverlapping(inp, out, н);
}

/// `np.maximum(a, b)` — с распространением NaN (в отличие от Rust `f64::max`, который NaN
/// «проглатывает» и возвращает второй аргумент).
#[inline]
pub(crate) fn максимум(a: f64, b: f64) -> f64 {
    if a.is_nan() || b.is_nan() {
        f64::NAN
    } else if a > b {
        a
    } else {
        b
    }
}

/// `зажать(a, низ, верх)` одним проходом — та же семантика ufunc `clip`, что у numpy:
/// NaN проходит насквозь, `−0.0` остаётся `−0.0` (строгие сравнения), `низ`/`верх` — границы.
#[inline]
pub(crate) fn зажать(a: f64, низ: f64, верх: f64) -> f64 {
    if a.is_nan() {
        a
    } else if a < низ {
        низ
    } else if a > верх {
        верх
    } else {
        a
    }
}

/// `np.minimum(a, b)` — с распространением NaN, как у numpy (не `f64::min`, который NaN
/// «проглатывает» и возвращает второй аргумент).
#[inline]
pub(crate) fn минимум(a: f64, b: f64) -> f64 {
    if a.is_nan() || b.is_nan() {
        f64::NAN
    } else if a < b {
        a
    } else {
        b
    }
}

/// `быстро.зажать(a, lo, hi)` для float — один проход над массивом, та же семантика ufunc
/// `clip`: NaN остаётся NaN, `−0.0` остаётся `−0.0` (сравнение с 0.0 ложно), поэтому знак нуля
/// не расходится с оригиналом.
#[no_mangle]
pub unsafe extern "C" fn clip_f64(src: *const f64, dst: *mut f64, n: usize, lo: f64, hi: f64) {
    for i in 0..n {
        let a = *src.add(i);
        *dst.add(i) = if a.is_nan() {
            a
        } else if a < lo {
            lo
        } else if a > hi {
            hi
        } else {
            a
        };
    }
}

/// Хвост `краска.в_кс`: отражательная кривая уже посчитана numpy (`m = clip(rgb) @ БАЗИСᵀ` — BLAS
/// суммирует не в явном порядке, и явный цикл в Rust разошёлся бы в последний бит, проверено
/// `probe_matmul.py`). Здесь остаток:
/// `r = пол + (потолок−пол)·m`, `s = r + рассеяние`, `k = (1−r)² / (2r) · s`.
///
/// Квадрат — умножением: `npy_pow` для степени 2 возвращает `a*a`, а не `pow(a, 2)`.
/// Деление идёт ДО умножения на s, как в оригинале.
#[no_mangle]
pub unsafe extern "C" fn ks_in_f64(
    m: *const f64,              // (n, полос)
    n: usize,
    полос: usize,
    пол: f64,
    потолок: f64,
    рассеяние: f64,
    out: *mut f64,              // (n, 2·полос): сначала K, потом S
) {
    let масштаб = потолок - пол;
    for i in 0..n {
        for б in 0..полос {
            let r = пол + масштаб * *m.add(i * полос + б);
            let s = r + рассеяние;
            let у = 1.0 - r;
            *out.add(i * 2 * полос + б) = (у * у) / (2.0 * r) * s;
            *out.add(i * 2 * полос + полос + б) = s;
        }
    }
}

/// Голова `краска.из_кс`: (n, 2·полос) → x (n, полос), ещё БЕЗ умножения на ОБРАТНОᵀ:
/// `q = max(K, 0) / max(S, 1e-9)`, `r = (1 + q) − sqrt(q² + 2q)`, `x = (r − пол) / (потолок−пол)`.
#[no_mangle]
pub unsafe extern "C" fn ks_mid_f64(
    кс: *const f64,             // (n, 2·полос)
    n: usize,
    полос: usize,
    пол: f64,
    потолок: f64,
    out: *mut f64,              // (n, полос)
) {
    let масштаб = потолок - пол;
    for i in 0..n {
        let src = std::slice::from_raw_parts(кс.add(i * 2 * полос), 2 * полос);
        for б in 0..полос {
            let q = максимум(src[б], 0.0) / максимум(src[полос + б], 1e-9);
            let r = (1.0 + q) - (q * q + 2.0 * q).sqrt();
            *out.add(i * полос + б) = (r - пол) / масштаб;
        }
    }
}

/// `срастание.Вал.сойти` целиком: `Ноша.в_струи` + `Ноша.сойти` одним проходом по гребням.
///
/// Всё поэлементно по `nr` — ни сумм, ни редукций, поэтому порядок сложения не играет и
/// совпадение с оригиналом побитовое. Указатели на строки `Струи` (`доля_к[c]`, `ношей[c]`,
/// `в_сыром[c]`, `кс[c]`) передаются готовыми: в Python это смежные строки, копия не нужна.
/// `струи` отсутствует — `доля_к`/`ношей`/`в_сыром`/`кс_струи` нулевые, `равно` = 1.0, и
/// шаг `в_струи` пропускается (как `if струи is None` в оригинале).
///
/// Состояние ноши (`объём`, `за_шаг`, `стёрто`) меняется на месте — как в оригинале.
#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub unsafe extern "C" fn nosha_soyti_f64(
    уходит: *const f64,         // (nr)
    кс_капли: *const f64,       // (nr, полос2)
    сыро: *const f64,           // (nr)
    объём: *mut f64,            // (nr) in/out
    за_шаг: *mut f64,           // (nr)
    кс: *const f64,             // (nr, полос2)
    стёрто: *mut f64,           // (nr) in/out
    доля_к: *const f64,        // (nr) строка c
    ношей: *mut f64,            // (nr) строка c
    в_сыром: *mut f64,          // (nr) строка c
    кс_струи: *mut f64,         // (nr, полос2) строка c
    равно: f64,
    тянет3: f64,
    out_кс: *mut f64,           // (nr, полос2) цвет того, что легло
    out_уходит: *mut f64,       // (nr) сколько из этого взято у капли
    nr: usize,
    полос2: usize,
) {
    let струи = !доля_к.is_null();
    for i in 0..nr {
        let mut уходит = *уходит.add(i);
        if струи {
            // Ноша.в_струи: место в струе, сколько сошло ношей, что осталось под своей краской
            let место = *доля_к.add(i) * уходит;
            let из_ноши = минимум(минимум(*объём.add(i), *за_шаг.add(i)), место);
            *объём.add(i) -= из_ноши;
            let g = из_ноши / максимум(место, 1e-12);
            *ношей.add(i) = g;
            *в_сыром.add(i) = максимум(*сыро.add(i), g);
            for б in 0..полос2 {
                *кс_струи.add(i * полос2 + б) = *кс.add(i * полос2 + б);
            }
            let с = минимум(*объём.add(i), максимум(*за_шаг.add(i) - из_ноши, 0.0));
            *стёрто.add(i) = с;
            *объём.add(i) -= с;
            уходит *= 1.0 - *доля_к.add(i) * *в_сыром.add(i);
        }
        // Ноша.сойти: гребень кладёт `уходит`, ноша сходит первой
        let из_ноши = минимум(минимум(*объём.add(i), *за_шаг.add(i)), тянет3 * равно * уходит);
        *объём.add(i) -= из_ноши;
        let g = из_ноши / максимум(уходит, 1e-12);
        for б in 0..полос2 {
            let к = i * полос2 + б;
            *out_кс.add(к) = *кс_капли.add(к) * (1.0 - g) + *кс.add(к) * g;
        }
        *out_уходит.add(i) = уходит - из_ноши;
    }
}

/// `срастание.Ноша.в_каплю`: несошедшая ноша вмешана в каплю; `стёрто` обнуляется на месте.
#[no_mangle]
pub unsafe extern "C" fn nosha_v_kaplyu_f64(
    капля: *const f64,          // (nr)
    кс_капли: *const f64,       // (nr, полос2)
    объём: *const f64,          // (nr) — ноша, что осталась на кончике
    стёрто: *mut f64,           // (nr) in/out
    кс: *const f64,             // (nr, полос2)
    out_капля: *mut f64,        // (nr)
    out_кс: *mut f64,           // (nr, полос2)
    nr: usize,
    полос2: usize,
) {
    for i in 0..nr {
        let новая = *капля.add(i) + *стёрто.add(i);
        *out_капля.add(i) = новая;
        let делитель = (*объём.add(i) + новая) > 1e-9 && новая > 1e-9;
        for б in 0..полос2 {
            let к = i * полос2 + б;
            // движок делит (`/ np.maximum(новая, 1e-12)`), а не умножает на обратное
            let в = (*кс_капли.add(к) * *капля.add(i) + *кс.add(к) * *стёрто.add(i))
                / максимум(новая, 1e-12);
            *out_кс.add(к) = if делитель { в } else { *кс_капли.add(к) };
        }
        *стёрто.add(i) = 0.0;
    }
}

/// Сумма как `np.sum` по непрерывному вектору float64: numpy складывает НЕ подряд, а
/// «насхопу» (pairwise) — и байты другого порядка сложения не совпадают. Алгоритм взят из
/// `numpy/core/src/umath/funcs.c.src`: меньше 8 — подряд; до 128 — восемь накопителей, затем
/// `((r0+r1)+(r2+r3))+((r4+r5)+(r6+r7))` и остаток подряд; больше — рекурсия пополам, граница
/// округлена вниз до кратного 8.
pub(crate) fn parная_сумма(a: &[f64]) -> f64 {
    let n = a.len();
    if n == 0 {
        return 0.0;
    }
    if n < 8 {
        let mut s = 0.0;
        for x in a {
            s += *x;
        }
        return s;
    }
    if n <= 128 {
        let главный = (n / 8) * 8;
        let mut r = [0.0f64; 8];
        let mut i = 0;
        while i < главный {
            for j in 0..8 {
                r[j] += a[i + j];
            }
            i += 8;
        }
        let mut s = ((r[0] + r[1]) + (r[2] + r[3])) + ((r[4] + r[5]) + (r[6] + r[7]));
        for x in &a[главный..] {
            s += *x;
        }
        return s;
    }
    let половина = n / 2 - (n / 2) % 8;
    parная_сумма(&a[..половина]) + parная_сумма(&a[половина..])
}

/// `parная_сумма` наружу (для сверки и для ядер, которые считают её сами).
#[no_mangle]
pub unsafe extern "C" fn parnaya_summ_f64(a: *const f64, n: usize) -> f64 {
    parная_сумма(std::slice::from_raw_parts(a, n))
}

/// `срастание.Вал.перелив` вместе с `Ноша.взять`: что не влезло на кончик — записано валом за
/// кромкой следа, остальное подобранное — ношей на кончик (или в каплю / вверх по ворсу).
///
/// Два места, где нельзя было просто «перемножить поэлементно»:
/// * `лишнее = зажать(…, 0.0, чужая)` — верхняя граница ВЕКТОР, у numpy это `clip` со строго
///   `<`/`>` (знак нуля сохраняется), а не `min/max`;
/// * `v[m].sum()` и `(кс_холста[m] * v[m, None]).sum(axis=0)` — суммирование. По строке (`v[m]`)
///   numpy идёт pairwise (`parная_сумма`), а по столбцам (`axis=0` от непрерывной (nr, полос2))
///   — обычным циклом по строкам, потому что редукция идёт не по непрерывной оси. Оба порядка
///   здесь воспроизведены; другой порядок разошёлся бы в последний бит.
///
/// Состояние ноши (`объём`, `кс`, `за_шаг`, `вверх`, `вверх_кс`) правится на месте.
#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub unsafe extern "C" fn val_pereliv_f64(
    новая: *mut f64,            // (nr) in/out: капля
    полная: *const f64,         // (nr)
    чужая: *mut f64,            // (nr) in/out: подобранное
    кс_холста: *const f64,      // (nr, полос2)
    место: *const f64,          // (nr) | null — сколько влезает ношей в струи
    объём: *mut f64,            // (nr) in/out
    кс: *mut f64,               // (nr, полос2) in/out
    за_шаг: *mut f64,           // (nr) in/out
    вверх: *mut f64,            // (nr) in/out
    вверх_кс: *mut f64,         // (nr, полос2) in/out
    лево: *const u8,            // (nr) — на какую сторону кисти вал ложится
    вал_объём: *mut f64,        // (2) строка `Вал.объём[c]`
    вал_кс: *mut f64,           // (2, полос2) строка `Вал.кс[c]`
    шагов: f64,
    тянет0: f64,
    держит: f64,
    в_каплю: f64,
    ширина: *const f64,         // (nr) — ширина гребня: вал считается на её единицу длины
    nr: usize,
    полос2: usize,
) {
    let (новая, чужая) = (std::slice::from_raw_parts_mut(новая, nr),
                          std::slice::from_raw_parts_mut(чужая, nr));
    let (объём, вверх, за_шаг) = (std::slice::from_raw_parts_mut(объём, nr),
                                  std::slice::from_raw_parts_mut(вверх, nr),
                                  std::slice::from_raw_parts_mut(за_шаг, nr));
    let полный = std::slice::from_raw_parts(полная, nr);
    let лево = std::slice::from_raw_parts(лево, nr);
    let место: Option<&[f64]> = if место.is_null() { None }
        else { Some(std::slice::from_raw_parts(место, nr)) };
    let кх = |i: usize, б: usize| *кс_холста.add(i * полос2 + б);

    // ── что не влезло на кончик ───────────────────────────────────────────────
    let mut хоть_что = false;
    let mut лишнее = vec![0.0f64; nr];
    for i in 0..nr {
        // `несёт = ноша.объём + ноша.вверх` — отдельная операция движка, потом `новая + несёт`;
        // другая ассоциация сложения (`(новая + объём) + вверх`) даёт другой последний бит
        let перебор = новая[i] + (объём[i] + вверх[i]) - держит * полный[i];
        let в = зажать(перебор, 0.0, чужая[i]);
        лишнее[i] = в;
        хоть_что |= в != 0.0;
        новая[i] -= в;
        чужая[i] -= в;
    }
    // ── `Ноша.взять`: остальное подобранное — ношей, не влезшее — в каплю/вверх ─
    let mut в_каплю_рез = vec![0.0f64; nr];
    for i in 0..nr {
        let просит = тянет0 * чужая[i];
        let в_ношу = match место { None => просит, Some(м) => минимум(просит, м[i]) };
        let новый = объём[i] + в_ношу;
        let было = объём[i];
        for б in 0..полос2 {
            let к = i * полос2 + б;
            // движок делит (`/ np.maximum(новый, 1e-12)`); умножение на обратное расходится на ULP
            *кс.add(к) = (*кс.add(к) * было + кх(i, б) * в_ношу) / максимум(новый, 1e-12);
        }
        объём[i] = новый;
        if в_ношу > 0.0 {
            за_шаг[i] = новый / шагов;
        }
        match место {
            None => в_каплю_рез[i] = чужая[i] - в_ношу,
            Some(_) => {
                let ушло = (1.0 - в_каплю) * (просит - в_ношу);
                let новый2 = вверх[i] + ушло;
                let было = вверх[i];
                for б in 0..полос2 {
                    let к = i * полос2 + б;
                    *вверх_кс.add(к) = (*вверх_кс.add(к) * было + кх(i, б) * ушло)
                        / максимум(новый2, 1e-12);
                }
                вверх[i] = новый2;
                в_каплю_рез[i] = чужая[i] - в_ношу - ушло;
            }
        }
        новая[i] = новая[i] - чужая[i] + в_каплю_рез[i];
        чужая[i] = в_каплю_рез[i];
    }
    // ── вал за кромкой: объём и цвет по обе стороны, в порядке numpy ───────────
    if хоть_что {
        for ст in 0..2 {
            let mut v = Vec::with_capacity(nr);
            let m: Vec<usize> = (0..nr).filter(|&i| (лево[i] != 0) == (ст == 0)).collect();
            for &i in &m {
                v.push(лишнее[i] * *ширина.add(i));
            }
            let итог = parная_сумма(&v);
            *вал_объём.add(ст) = итог;
            let з = максимум(итог, 1e-12);
            for б in 0..полос2 {
                // `axis=0` по непрерывной (nr, полос2): обычный цикл по строкам, не pairwise
                let mut с = 0.0;
                for (k, &i) in m.iter().enumerate() {
                    с += кх(i, б) * v[k];
                }
                *вал_кс.add(ст * полос2 + б) = с / з;      // движок делит, не умножает на обратное
            }
        }
    }
}

#[no_mangle]
pub extern "C" fn ping() -> i32 {
    7
}
