// rng.rs — numpy-совместимый PCG64 + SeedSequence, побитово.
//
// Зачем: `борозды`, `пряди`, `зерно`, `путь`, `набор` и половина тела мазка берут случайные
// числа из `numpy.random.Generator`. Сдвиг на одно число меняет весь мазок, поэтому перенос этих
// блоков в Rust без ПОБИТОВОГО генератора невозможен. Здесь он: тот же PCG64 (128-битная
// арифметика, XSL-RR на выходе), тот же `SeedSequence` (O'Neill seed_seq: hashmix/mix), те же
// формы `uniform`/`normal`/`integers` (зиккурат из numpy, Lemire для границ).
//
// Сверка: `разработка/rng_probe.py` — 10^6 чисел каждого метода на десятках сидов, побитово.

use crate::ziggurat_tables::{
    FI_DOUBLE, KE_DOUBLE, KI_DOUBLE, WE_DOUBLE, WI_DOUBLE, ZIGGURAT_EXP_R,
    ZIGGURAT_NOR_INV_R, ZIGGURAT_NOR_R,
};

// Си-рантаймные log1p/exp — те же, что у numpy (`np.log1p`, `np.exp`); проверено probe_libm.py.
extern "C" {
    fn log1p(x: f64) -> f64;
    fn exp(x: f64) -> f64;
}

// ---------------------------------------------------------------- SeedSequence (numpy bit_generator.pyx)
const INIT_A: u32 = 0x43b0d7e5;
const MULT_A: u32 = 0x931e8875;
const INIT_B: u32 = 0x8b51f9dd;
const MULT_B: u32 = 0x58f38ded;
const MIX_MULT_L: u32 = 0xca01f9dd;
const MIX_MULT_R: u32 = 0x4973f715;
const XSHIFT: u32 = 16;

#[inline]
fn hashmix(value: u32, хэш: &mut u32) -> u32 {
    let mut v = value ^ *хэш;
    *хэш = хэш.wrapping_mul(MULT_A);
    v = v.wrapping_mul(*хэш);
    v ^= v >> XSHIFT;
    v
}

#[inline]
fn mix(x: u32, y: u32) -> u32 {
    let mut r = MIX_MULT_L.wrapping_mul(x).wrapping_sub(MIX_MULT_R.wrapping_mul(y));
    r ^= r >> XSHIFT;
    r
}

/// `SeedSequence(entropy, spawn_key=…).generate_state(n, uint32)`.
/// `entropy` — целые слова (младшие 32 бита вперёд, как `_int_to_uint32_array`); `spawn_key` — кортеж.
fn generate_state(entropy: &[u32], spawn_key: &[u32], pool_size: usize, n_words: usize) -> Vec<u32> {
    // get_assembled_entropy
    let mut run = entropy.to_vec();
    if !spawn_key.is_empty() && run.len() < pool_size {
        run.resize(pool_size, 0); // numpy: fill to pool_size, только если есть spawn_key (gh-16539)
    }
    let mut все = run;
    все.extend_from_slice(spawn_key);

    // mix_entropy
    let mut mixer: Vec<u32> = vec![0; pool_size];
    let mut хэш = INIT_A;
    for i in 0..pool_size {
        mixer[i] = if i < все.len() { hashmix(все[i], &mut хэш) } else { hashmix(0, &mut хэш) };
    }
    for i_src in 0..pool_size {
        for i_dst in 0..pool_size {
            if i_src != i_dst {
                mixer[i_dst] = mix(mixer[i_dst], hashmix(mixer[i_src], &mut хэш));
            }
        }
    }
    for i_src in pool_size..все.len() {
        for i_dst in 0..pool_size {
            mixer[i_dst] = mix(mixer[i_dst], hashmix(все[i_src], &mut хэш));
        }
    }

    // generate_state(n_words, uint32)
    let mut хэш2 = INIT_B;
    let mut state = Vec::with_capacity(n_words);
    for i in 0..n_words {
        let mut данные = mixer[i % pool_size];
        данные ^= хэш2;
        хэш2 = хэш2.wrapping_mul(MULT_B);
        данные = данные.wrapping_mul(хэш2);
        данные ^= данные >> XSHIFT;
        state.push(данные);
    }
    state
}

// ---------------------------------------------------------------- PCG64
const MULT_HI: u64 = 2549297995355413924;
const MULT_LO: u64 = 4865540595714422341;

/// Состояние PCG64 ровно как у numpy (`pcg64_get_state`): 128-битные state/inc + половинный буфер u32.
#[repr(C)]
pub struct Pcg {
    pub state_hi: u64,
    pub state_lo: u64,
    pub inc_hi: u64,
    pub inc_lo: u64,
    pub has_uint32: u32,
    pub uinteger: u32,
}

impl Pcg {
    /// `pcg64_set_seed`: inc = (initseq << 1) | 1; state = 0; step; state += initstate; step.
    fn seed(initstate_hi: u64, initstate_lo: u64, initseq_hi: u64, initseq_lo: u64) -> Pcg {
        let inc_hi = (initseq_hi << 1) | (initseq_lo >> 63);
        let inc_lo = (initseq_lo << 1) | 1;
        let mut r = Pcg {
            state_hi: 0,
            state_lo: 0,
            inc_hi,
            inc_lo,
            has_uint32: 0,
            uinteger: 0,
        };
        r.шаг();
        // state += initstate
        let (lo, перенос) = r.state_lo.overflowing_add(initstate_lo);
        r.state_lo = lo;
        r.state_hi = r.state_hi.wrapping_add(initstate_hi).wrapping_add(u64::from(перенос));
        r.шаг();
        r
    }

    #[inline]
    fn seed_seq(&mut self, entropy: &[u32], spawn_key: &[u32]) {
        let val = generate_state(entropy, spawn_key, 4, 8); // 4 × uint64
        let initstate_hi = (u64::from(val[1]) << 32) | u64::from(val[0]);
        let initstate_lo = (u64::from(val[3]) << 32) | u64::from(val[2]);
        let initseq_hi = (u64::from(val[5]) << 32) | u64::from(val[4]);
        let initseq_lo = (u64::from(val[7]) << 32) | u64::from(val[6]);
        *self = Pcg::seed(initstate_hi, initstate_lo, initseq_hi, initseq_lo);
    }

    /// `pcg_setseq_128_step_r`: state = state*mult + inc (128×128 → младшие 128 бит).
    #[inline]
    pub(crate) fn шаг(&mut self) {
        // Полное 128-битное произведение state * MULT (обе части 64 бит), mod 2^128.
        let м_ло = self.state_lo;
        let м_хи = self.state_hi;
        let ло = м_ло.wrapping_mul(MULT_LO);
        let хи = (м_хи.wrapping_mul(MULT_LO))
            .wrapping_add(м_ло.wrapping_mul(MULT_HI))
            .wrapping_add(((м_ло as u128) * (MULT_LO as u128) >> 64) as u64);
        let (n_lo, перенос) = ло.overflowing_add(self.inc_lo);
        let n_hi = хи.wrapping_add(self.inc_hi).wrapping_add(u64::from(перенос));
        self.state_lo = n_lo;
        self.state_hi = n_hi;
    }

    /// `pcg_output_xsl_rr_128_64`: rotr64(hi ^ lo, hi >> 58).
    #[inline]
    pub(crate) fn next_u64(&mut self) -> u64 {
        self.шаг();
        let x = self.state_hi ^ self.state_lo;
        let rot = (self.state_hi >> 58) as u32;
        x.rotate_right(rot)
    }

    /// `pcg64_next32`: половинный буфер.
    #[inline]
    pub(crate) fn next_u32(&mut self) -> u32 {
        if self.has_uint32 != 0 {
            self.has_uint32 = 0;
            return self.uinteger;
        }
        let n = self.next_u64();
        self.has_uint32 = 1;
        self.uinteger = (n >> 32) as u32;
        (n & 0xFFFF_FFFF) as u32
    }

    /// `pcg64_double` = `next_double`: `(next_uint64 >> 11) * (1/2^53)`.
    #[inline]
    pub(crate) fn next_double(&mut self) -> f64 {
        let n = self.next_u64();
        ((n >> 11) as f64) * (1.0 / 9007199254740992.0)
    }
}

// ---------------------------------------------------------------- распределения (distributions.c)

/// `random_standard_normal`: 256-ступенчатый зиккурат, 1-в-1.
pub(crate) fn standard_normal(r: &mut Pcg) -> f64 {
    loop {
        let mut u = r.next_u64();
        let idx = (u & 0xff) as usize;
        u >>= 8;
        let rabs = (u >> 1) & 0x000F_FFFF_FFFF_FFFF;
        let знак = (u & 1) != 0;
        let mut x = (rabs as f64) * WI_DOUBLE[idx];
        if знак {
            x = -x; // `* sign_double[...]`: у нуля это даёт −0.0, как numpy
        }
        if rabs < KI_DOUBLE[idx] {
            return x;
        }
        if idx == 0 {
            loop {
                let xx = -ZIGGURAT_NOR_INV_R * unsafe { log1p(-r.next_double()) };
                let yy = -unsafe { log1p(-r.next_double()) };
                if yy + yy > xx * xx {
                    return if ((rabs >> 8) & 1) != 0 {
                        -(ZIGGURAT_NOR_R + xx)
                    } else {
                        ZIGGURAT_NOR_R + xx
                    };
                }
            }
        } else if (FI_DOUBLE[idx - 1] - FI_DOUBLE[idx]) * r.next_double() + FI_DOUBLE[idx]
            < unsafe { exp(-0.5 * x * x) }
        {
            return x;
        }
    }
}

/// `random_standard_exponential` (зиккурат для ровных), нужен `poisson`; держим на будущее.
#[allow(dead_code)]
fn standard_exponential(r: &mut Pcg) -> f64 {
    loop {
        let mut u = r.next_u64();
        u >>= 3;
        let idx = (u & 0xFF) as usize;
        u >>= 8;
        let x = (u as f64) * WE_DOUBLE[idx];
        if u < KE_DOUBLE[idx] {
            return x;
        }
        // unlikely: idx == 0 → ziggurat_exp_r - log1p(-U); иначе проверка exp
        if idx == 0 {
            return ZIGGURAT_EXP_R - unsafe { log1p(-r.next_double()) };
        }
        if (FI_DOUBLE[idx - 1] - FI_DOUBLE[idx]) * r.next_double() + FI_DOUBLE[idx]
            < unsafe { exp(-x) }
        {
            return x;
        }
    }
}

/// `random_uniform` = low + range * next_double.
#[inline]
pub(crate) fn uniform(r: &mut Pcg, low: f64, high: f64) -> f64 {
    low + (high - low) * r.next_double()
}

/// `random_bounded_uint32` (Lemire) — то, что numpy делает для границ < 2^32.
fn bounded_u32(r: &mut Pcg, rng: u32) -> u32 {
    if rng == 0 {
        return 0;
    }
    if rng == 0xFFFF_FFFF {
        return r.next_u32();
    }
    let rng_excl = rng.wrapping_add(1);
    let threshold = (0xFFFF_FFFFu32.wrapping_sub(rng)) % rng_excl;
    loop {
        let m = (r.next_u32() as u64) * (rng_excl as u64);
        let leftover = (m & 0xFFFF_FFFF) as u32;
        if leftover >= threshold {
            return (m >> 32) as u32;
        }
    }
}

/// `random_bounded_uint64` (Lemire) для границ ≥ 2^32.
fn bounded_u64(r: &mut Pcg, rng: u64) -> u64 {
    if rng == 0 {
        return 0;
    }
    if rng == 0xFFFF_FFFF_FFFF_FFFF {
        return r.next_u64();
    }
    let rng_excl = rng.wrapping_add(1);
    let threshold = (u64::MAX.wrapping_sub(rng)) % rng_excl;
    loop {
        let m = (r.next_u64() as u128) * (rng_excl as u128);
        let leftover = (m & 0xFFFF_FFFF_FFFF_FFFF) as u64;
        if leftover >= threshold {
            return (m >> 64) as u64;
        }
    }
}

// ---------------------------------------------------------------- FFI

/// Новый генератор: `SeedSequence(entropy, spawn_key=spawn_key_ptr[..n])`.
/// Возвращает указатель на `Pcg` (владеет Rust; освобождать `rng_free`).
#[no_mangle]
pub unsafe extern "C" fn rng_new(entropy_lo: u64, spawn_ptr: *const u64, n_spawn: usize) -> *mut Pcg {
    let mut энтропия = Vec::new();
    let mut x = entropy_lo;
    if x == 0 {
        энтропия.push(0u32);
    }
    while x > 0 {
        энтропия.push((x & 0xFFFF_FFFF) as u32);
        x >>= 32;
    }
    let mut spawn_key = Vec::with_capacity(n_spawn);
    for i in 0..n_spawn {
        let mut v = *spawn_ptr.add(i);
        if v == 0 {
            spawn_key.push(0u32);
        }
        while v > 0 {
            spawn_key.push((v & 0xFFFF_FFFF) as u32);
            v >>= 32;
        }
    }
    let mut r = Pcg {
        state_hi: 0,
        state_lo: 0,
        inc_hi: 0,
        inc_lo: 0,
        has_uint32: 0,
        uinteger: 0,
    };
    r.seed_seq(&энтропия, &spawn_key);
    Box::into_raw(Box::new(r))
}

/// Копия генератора (тот же поток, дальше — независимо).
#[no_mangle]
pub unsafe extern "C" fn rng_clone(r: *const Pcg) -> *mut Pcg {
    let r = &*r;
    Box::into_raw(Box::new(Pcg {
        state_hi: r.state_hi,
        state_lo: r.state_lo,
        inc_hi: r.inc_hi,
        inc_lo: r.inc_lo,
        has_uint32: r.has_uint32,
        uinteger: r.uinteger,
    }))
}

#[no_mangle]
pub unsafe extern "C" fn rng_free(r: *mut Pcg) {
    drop(Box::from_raw(r));
}

/// Снимок/восстановление состояния (сверка «после N контактов», как у цикла).
#[no_mangle]
pub unsafe extern "C" fn rng_state(r: *const Pcg, out: *mut u64) {
    let r = &*r;
    *out = r.state_hi;
    *out.add(1) = r.state_lo;
    *out.add(2) = r.inc_hi;
    *out.add(3) = r.inc_lo;
    *out.add(4) = u64::from(r.has_uint32);
    *out.add(5) = u64::from(r.uinteger);
}

#[no_mangle]
pub unsafe extern "C" fn rng_set_state(r: *mut Pcg, in_ptr: *const u64) {
    let r = &mut *r;
    r.state_hi = *in_ptr;
    r.state_lo = *in_ptr.add(1);
    r.inc_hi = *in_ptr.add(2);
    r.inc_lo = *in_ptr.add(3);
    r.has_uint32 = *in_ptr.add(4) as u32;
    r.uinteger = *in_ptr.add(5) as u32;
}

#[no_mangle]
pub unsafe extern "C" fn rng_fill_double(r: *mut Pcg, out: *mut f64, n: usize) {
    let r = &mut *r;
    for i in 0..n {
        *out.add(i) = r.next_double();
    }
}

#[no_mangle]
pub unsafe extern "C" fn rng_fill_raw(r: *mut Pcg, out: *mut u64, n: usize) {
    let r = &mut *r;
    for i in 0..n {
        *out.add(i) = r.next_u64();
    }
}

#[no_mangle]
pub unsafe extern "C" fn rng_fill_uniform(r: *mut Pcg, out: *mut f64, n: usize, low: f64, high: f64) {
    let r = &mut *r;
    for i in 0..n {
        *out.add(i) = uniform(r, low, high);
    }
}

#[no_mangle]
pub unsafe extern "C" fn rng_fill_normal(r: *mut Pcg, out: *mut f64, n: usize, loc: f64, scale: f64) {
    let r = &mut *r;
    for i in 0..n {
        *out.add(i) = loc + scale * standard_normal(r);
    }
}

/// `Generator.integers(low, high)`: границы < 2^32 — 32-битный Lemire (как numpy), иначе 64-битный.
#[no_mangle]
pub unsafe extern "C" fn rng_fill_integers(r: *mut Pcg, out: *mut i64, n: usize, low: i64, high: i64) {
    let r = &mut *r;
    let span = (high - low) as u64;
    if span == 0 {
        for i in 0..n {
            *out.add(i) = low;
        }
        return;
    }
    let rng = span - 1;
    for i in 0..n {
        let v = if rng <= 0xFFFF_FFFF { u64::from(bounded_u32(r, rng as u32)) } else { bounded_u64(r, rng) };
        *out.add(i) = low.wrapping_add(v as i64);
    }
}

/// Отладка сверки SeedSequence: пишет n слов, сколько даёт `generate_state(n, uint32)`.
#[no_mangle]
pub unsafe extern "C" fn rng_generate_state(entropy_lo: u64, spawn_ptr: *const u64, n_spawn: usize,
                                            out: *mut u32, n_words: usize) {
    let mut энтропия = Vec::new();
    let mut x = entropy_lo;
    if x == 0 {
        энтропия.push(0u32);
    }
    while x > 0 {
        энтропия.push((x & 0xFFFF_FFFF) as u32);
        x >>= 32;
    }
    let mut spawn_key = Vec::with_capacity(n_spawn);
    for i in 0..n_spawn {
        let mut v = *spawn_ptr.add(i);
        if v == 0 {
            spawn_key.push(0u32);
        }
        while v > 0 {
            spawn_key.push((v & 0xFFFF_FFFF) as u32);
            v >>= 32;
        }
    }
    let state = generate_state(&энтропия, &spawn_key, 4, n_words);
    for i in 0..n_words {
        *out.add(i) = state[i];
    }
}

/// Сверка зиккурата: сколько чисел, за сколько шагов — для отчёта.
#[no_mangle]
pub unsafe extern "C" fn rng_one_double(r: *mut Pcg) -> f64 {
    (*r).next_double()
}

#[no_mangle]
pub unsafe extern "C" fn rng_one_normal(r: *mut Pcg) -> f64 {
    standard_normal(&mut *r)
}

#[allow(dead_code)]
unsafe fn _unused(r: &mut Pcg) -> f64 {
    standard_exponential(r)
}
