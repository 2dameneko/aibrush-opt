// ton.rs — `борозда.тон_борозды(...)` целиком, 1-в-1 с numpy.
//
// Оригинал (борозда.py:235):
//   скребёт = бор[0]                       — (N, nv) по ведущим волоскам (nv = с.nr − 1)
//   для _БОР_ТОН_ВЕС[0] (=2) проходов:
//     q = обложить(скребёт, ((0,0),(1,1)), край=True)   — np.pad mode='edge' по столбцам
//     скребёт = 0.25·q[:,:-2] + 0.5·q[:,1:-1] + 0.25·q[:,2:]   (N, nv)
//   L = int(_БОР_ТОН_ВЕС[2]/ds) | 1        — 12/ds, нечётное
//   q = np.cumsum(обложить(скребёт, ((L//2+1, L//2),(0,0)), край=True), axis=0)
//   скребёт = скребёт − (q[L:] − q[:-L])/L                 — скользящее среднее по L строк (N, nv)
//   тёмное = k0·скребёт[:, с.вед] + k1·зажать(1−профиль−k2, 0, 1)   — (N, nm)
//   вес = масса^k_вес1 · видно^(1−k_вес1)                  — (N, nm)
//   среднее = (тёмное·вес).sum(axis=1)/max(вес.sum(axis=1),1e-9)    — (N, 1)
//   сдвиг = −недомес · зажать(тёмное−среднее, −k3, k3)     — (N, nm)
//   ответ = exp(сдвиг[:,:,None] · _БОР_ТОН[4][None,None,:])  — (N, nm, 3)
//
// Побитовость: sums по строке — pairwise `parная_сумма` (np.sum по непрерывной оси), pow/exp —
// из Си-рантайма (как numpy, проверено probe_pow/probe_libm). Порядок (0.25·a + 0.5·b) + 0.25·c —
// как numpy слева направо.
//
// Сверка: `dump_tonbor.py` + `verify_tonbor.py` — на настоящих мазках.

use crate::зажать;
use crate::parная_сумма;

extern "C" {
    fn pow(x: f64, y: f64) -> f64;
    fn exp(x: f64) -> f64;
}

/// Один `тон_борозды`. `nv` — по ведущим волоскам (скр), `nm` — по отсчётам профиля.
#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub unsafe extern "C" fn ton_borozdy_f64(
    скреб0: *const f64,   // бор[0] (n, nv)
    профиль: *const f64,  // (n, nm)
    масса: *const f64,    // (n, nm)
    видно: *const f64,    // (n, nm)
    ved: *const i64,      // (nm) — с.вед (индексы в скр)
    n: usize,
    nv: usize,
    nm: usize,
    недомес: f64,
    ds: f64,
    k0: f64,              // _БОР_ТОН[0]
    k1: f64,              // _БОР_ТОН[1]
    k2: f64,              // _БОР_ТОН[2]
    k3: f64,              // _БОР_ТОН[3]
    k4: *const f64,       // _БОР_ТОН[4] (3)
    веса0: f64,           // _БОР_ТОН_ВЕС[0] — проходов (2)
    веса1: f64,           // _БОР_ТОН_ВЕС[1] — степень (0.55)
    веса2: f64,           // _БОР_ТОН_ВЕС[2] — 12.0
    out: *mut f64,        // (n, nm, 3)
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

    // --- 2 прохода [0.25 0.5 0.25] по столбцам, край — повторить крайний
    let проходов = веса0 as usize;
    let mut а = Vec::with_capacity(n * nv);
    а.extend_from_slice(скр);
    for _ in 0..проходов {
        let mut б = vec![0f64; n * nv];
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

    // --- L, cumsum по строкам с край-обложкой, скользящее среднее
    let lf = веса2 / ds;
    let l0 = lf as i64 | 1;
    let l = l0.max(1) as usize;
    let верх = l / 2 + 1;
    let низ = l / 2;
    let всего = n + верх + низ;
    let mut cum = vec![0f64; всего * nv];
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
                нак[j] += а[src + j];
                cum[r * nv + j] = нак[j];
            }
        }
    }
    let mut скр2 = vec![0f64; n * nv];
    for i in 0..n {
        for j in 0..nv {
            let верх_c = cum[(i + l) * nv + j];
            let низ_c = cum[i * nv + j];
            скр2[i * nv + j] = а[i * nv + j] - (верх_c - низ_c) / (l as f64);
        }
    }

    // --- тёмное, вес, среднее по строке (pairwise), сдвиг, exp
    let mut тём_в = Vec::with_capacity(nm);
    let mut вес_в = Vec::with_capacity(nm);
    for i in 0..n {
        let стр = i * nm;
        let стк = i * nv;
        тём_в.clear();
        вес_в.clear();
        for j in 0..nm {
            let v_скр = скр2[стк + ved_s[j] as usize];
            let v_проф = зажать((1.0 - проф[стр + j]) - k2, 0.0, 1.0);
            let т = (k0 * v_скр) + (k1 * v_проф);
            тём_в.push(т);
            вес_в.push(pow(мас[стр + j], веса1) * pow(вид[стр + j], 1.0 - веса1));
        }
        let mut ч = Vec::with_capacity(nm);
        for j in 0..nm {
            ч.push(тём_в[j] * вес_в[j]);
        }
        let среднее = parная_сумма(&ч) / crate::максимум(parная_сумма(&вес_в), 1e-9);
        for j in 0..nm {
            let сдвиг = -недомес * зажать(тём_в[j] - среднее, -k3, k3);
            let база = (стр + j) * 3;
            for c in 0..3 {
                *out.add(база + c) = exp(сдвиг * k4s[c]);
            }
        }
    }
}
