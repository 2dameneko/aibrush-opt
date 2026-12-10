// noise.rs — `пряди._шум(rng, n, m, масштаб)` целиком, 1-в-1 с numpy и тем же RNG.
//
// Что делает оригинал (пряди.py:11):
//   масштаб = max(float(масштаб), 1.0)
//   шаги  = масштаб * (0.75 + 0.5 * rng.random(m))              — m doubles
//   k     = int(n / (масштаб * 0.75)) + 3
//   узлы  = rng.standard_normal((k, m))                          — k*m нормалей, по строкам (C-порядок)
//   t     = np.arange(n)[:, None] / шаги[None, :] + rng.random(m)[None, :]
//   i     = t.astype(np.intp)  (t ≥ 0 → trunc вниз)
//   f     = f * f * (3.0 − 2.0·f)
//   ответ = узлы[i, столбец]·(1−f) + узлы[i+1, столбец]·f
//
// Порядок потребления RNG: m double (шаги) → k·m нормалей (узлы) → m double (фаза). Без этого
// сдвиг на одно число меняет весь мазок. Состояние PCG64 — 6 u64 на входе/выходе (Pcg из rng.rs):
// `state_hi, state_lo, inc_hi, inc_lo, has_uint32, uinteger`.
//
// Сверка: `dump_noise.py` (снимок 11234 настоящих вызовов) + `verify_noise.py` — побитово.

use crate::rng::{standard_normal, Pcg};

/// Один `_шум`. `state` — 6 u64 (in/out), `out` — (n, m) C-порядок.
#[no_mangle]
pub unsafe extern "C" fn noise_f64(
    state: *mut u64,
    out: *mut f64,
    n: usize,
    m: usize,
    масштаб: f64,
) {
    let mut r = Pcg {
        state_hi: *state,
        state_lo: *state.add(1),
        inc_hi: *state.add(2),
        inc_lo: *state.add(3),
        has_uint32: *state.add(4) as u32,
        uinteger: *state.add(5) as u32,
    };
    шум_в(&mut r, out, n, m, масштаб);
    *state = r.state_hi;
    *state.add(1) = r.state_lo;
    *state.add(2) = r.inc_hi;
    *state.add(3) = r.inc_lo;
    *state.add(4) = r.has_uint32 as u64;
    *state.add(5) = r.uinteger as u64;
}

/// Тот же `_шум` для ядра, которое уже держит `Pcg` (`prosvet`): поток сдвигается на месте.
pub(crate) unsafe fn шум_в(r: &mut Pcg, out: *mut f64, n: usize, m: usize, масштаб: f64) {
    let масштаб = if масштаб > 1.0 { масштаб } else { 1.0 };

    // шаги: m doubles
    let mut шаги = vec![0f64; m];
    for j in 0..m {
        шаги[j] = масштаб * (0.75 + 0.5 * r.next_double());
    }

    // узлы: k*m нормалей, по строкам (C-порядок) — точно как `standard_normal((k, m))`
    let kf = n as f64 / (масштаб * 0.75);
    let k = kf as usize + 3; // int(n / (масштаб*0.75)) + 3
    let mut узлы = vec![0f64; k * m];
    for i in 0..k * m {
        узлы[i] = standard_normal(r);
    }

    // фаза: m doubles
    let mut фаза = vec![0f64; m];
    for j in 0..m {
        фаза[j] = r.next_double();
    }

    // t = i / шаги[j] + фаза[j]; f = f*f*(3 - 2f); ответ
    let узл = std::slice::from_raw_parts(узлы.as_ptr(), k * m);
    for i in 0..n {
        let стр = i * m;
        for j in 0..m {
            let t = (i as f64) / шаги[j] + фаза[j];
            let idx = t as i64;
            let f = t - idx as f64;
            let сг = (f * f) * (3.0 - 2.0 * f);
            let инд = idx as usize;
            let a = узл[инд * m + j];
            let b = узл[(инд + 1) * m + j];   // numpy: узлы[i+1] — вне кадра IndexError, как здесь panic
            *out.add(стр + j) = a * (1.0 - сг) + b * сг;
        }
    }
}
