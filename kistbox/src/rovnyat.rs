// rovnyat.rs — `укладка._ровнять` целиком, побитово с numpy: 13,5 с листа (19 %).
//
// Что считается (движок, строки 383..435):
//   1. своя плёнка `есть` = мениск(V > 0.69·тау) + дыры + шов с лежащей сырой плёнкой;
//   2. толщина ровняется тремя средними по квадрату (`_коробка` трижды), объём тот же;
//   3. шов выравнивается `_сравнять_шов` (своя плёнка + лежащая), часть отдаёт `ушло`;
//   4. пигмент сходится к среднему тону (ветка `краски is None` — одна краска, снимок:
//      краски всегда None, `_тон_набора` 0);
//   5. в шов пигмент приходит с обоих берегов своей краской.
//
// Побитовость держится на трёх вещах, проверенных отдельно:
//   * свёртки — те же ядра lib.rs (`один`/`три`/`каналы`/`каналы2`), сверены с numpy;
//   * суммы — КОЛБЭК `np.sum`: np.sum(float64) не всегда pairwise (на 9030 — SIMD-2, на 89680 —
//     8-акк; probe_sum_models.py), поэтому своя редукция не годится;
//   * цвет (`в_кс`/`из_кс`) — КОЛБЭКИ numpy тех же массивов: BLAS меняет порядок с размером
//     (gemv для n=1, dgemm для n>=2), угадывать нельзя (probe_vks_bulk.py: n=1/2/5/500 — разное).
//     Колбэк получает ровно тот массив, что движок, — побитово по построению.
//
// Сверка: `dump_rovnyat.py --full N` + `verify_rovnyat.py` — побитово на настоящих мазках.

use crate::masks::{дыры_в, круг_в, мениск_в, рамка_под, шов_в};
use crate::{зажать, каналы, каналы2, максимум, один, три};

/// `np.sum` на непрерывном буфере float64 (побитовый эталон numpy).
type SumFn = extern "C" fn(*const f64, usize) -> f64;
/// `краска.в_кс`: rgb (n,3) C-непрерывный → кс (n, 2·полос).
type VksFn = extern "C" fn(*const f64, usize, usize, *mut f64);
/// `краска.из_кс`: кс (n, 2·полос) → rgb (n, 3).
type IksFn = extern "C" fn(*const f64, usize, usize, *mut f64);

/// Сумма буфера колбэком numpy (NULL — свой `parная_сумма`, для стенда без колбэка).
#[inline]
unsafe fn сумма(buf: &[f64], cb: *const ()) -> f64 {
    if cb.is_null() {
        crate::parная_сумма(buf)
    } else {
        let f: SumFn = std::mem::transmute(cb);
        f(buf.as_ptr(), buf.len())
    }
}

/// `в_кс` массива (n, 3) колбэком numpy (тот же вызов, что движок).
unsafe fn в_кс_массив(rgb: *const f64, n: usize, полос: usize, cb: *const (), out: *mut f64) {
    if n == 0 {
        return;
    }
    let f: VksFn = std::mem::transmute(cb);
    f(rgb, n, полос, out);
}

/// `из_кс` массива (n, 2·полос) колбэком numpy.
unsafe fn из_кс_массив(кс: *const f64, n: usize, полос: usize, cb: *const (), out: *mut f64) {
    if n == 0 {
        return;
    }
    let f: IksFn = std::mem::transmute(cb);
    f(кс, n, полос, out);
}

/// Python `round`: пол-в-половину ЧЁТНУЮ (Rust `round` уводит от нуля).
#[inline]
fn round_py(x: f64) -> f64 {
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

/// Кадр: стопы полуоткрытые, обрезаны холстом.
#[inline]
fn кадр_под(a: &[u8], h: usize, w: usize, поле: usize) -> Option<(usize, usize, usize, usize)> {
    рамка_под(a, h, w, поле).map(|(y0, y1, x0, x1)| (y0, y1.min(h), x0, x1.min(w)))
}

unsafe fn box1(src: &[f64], h: usize, w: usize, r: usize, dst: &mut [f64]) {
    let mut с = vec![0f64; crate::scratch_len(h, w, r)];
    один(src.as_ptr(), dst.as_mut_ptr(), с.as_mut_ptr(), h, w, r);
}

unsafe fn box2(src: &[f64], h: usize, w: usize, r: usize, dst: &mut [f64]) {
    let mut с = vec![0f64; crate::scratch_len(h, w, r)];
    let mut t = vec![0f64; src.len()];
    один(src.as_ptr(), t.as_mut_ptr(), с.as_mut_ptr(), h, w, r);
    один(t.as_ptr(), dst.as_mut_ptr(), с.as_mut_ptr(), h, w, r);
}

unsafe fn box3(src: &[f64], h: usize, w: usize, r: usize, dst: &mut [f64]) {
    let mut с = vec![0f64; crate::scratch_len(h, w, r)];
    три(src.as_ptr(), dst.as_mut_ptr(), с.as_mut_ptr(), h, w, r);
}

unsafe fn box_ch2(src: &[f64], c: usize, h: usize, w: usize, r: usize, dst: &mut [f64]) {
    let mut с = vec![0f64; crate::scratch_len(h, w, r)];
    каналы2(src.as_ptr(), dst.as_mut_ptr(), с.as_mut_ptr(), c, h, w, r);
}

/// `укладка._ровнять(V, цвет, W, доля, тау, рядом, ц_рядом, трогает, след, краски=None)`.
/// Ответ: 1 — `ушло` есть (в движке не None), 0 — нет (ушло вне кадра — нули).
#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub unsafe extern "C" fn rovnyat_f64(
    v: *const f64,
    v2: *mut f64,
    color: *mut f64,
    h: usize,
    w: usize,
    ширина: f64,
    доля: f64,
    тау: f64,
    рядом: *const f64,
    ц_рядом: *const f64,
    трогает: *const f64,
    след: *const f64,
    ушло: *mut f64,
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
    sum_cb: *const (),       // np.sum
    vks_cb: *const (),       // краска.в_кс
    iks_cb: *const (),       // краска.из_кс
) -> i32 {
    let n = h * w;
    let два = 2 * полос;
    let v = std::slice::from_raw_parts(v, n);

    for i in 0..n {
        *v2.add(i) = v[i];
    }
    for i in 0..n {
        *ушло.add(i) = 0.0;
    }

    let r = std::cmp::max(2, round_py(ровно * ширина) as usize);
    let mut nn = std::cmp::max(2, round_py(ровно_щель * ширина) as usize);

    // --- своя плёнка
    let mut своя = vec![0u8; n];
    for i in 0..n {
        своя[i] = if v[i] > 0.69 * тау { 1 } else { 0 };
    }
    let mut есть = vec![0u8; n];
    мениск_в(&своя, h, w, 0.5 * nn as f64, &mut есть);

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
            ч[i] = if *рядом.add(i) > 0.69 * тау && *след.add(i) > 0.5 { 1 } else { 0 };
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
                сл_св[i] = if *трогает.add(i) > мениск2 { 1 } else { 0 };
                сл_ч[i] = if *след.add(i) > мениск2 { 1 } else { 0 };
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
        let порог = максимум(мениск0 * ширина, мениск1);
        nn = std::cmp::max(nn, порог.ceil() as usize);
    }

    let mut есть_f = vec![0f64; n];
    for i in 0..n {
        есть_f[i] = if есть[i] != 0 { 1.0 } else { 0.0 };
    }

    // --- толщина: три средних по квадрату
    let mut vе = vec![0f64; n];
    for i in 0..n {
        vе[i] = v[i] * есть_f[i];
    }
    {
        let mut б3 = vec![0f64; n];
        box3(&есть_f, h, w, r, &mut б3);
        let mut ут = vec![0f64; n];
        box3(&vе, h, w, r, &mut ут);
        for i in 0..n {
            let вес = максимум(б3[i], 1e-6);
            *v2.add(i) = v[i] + (ут[i] / вес - v[i]) * есть_f[i] * доля;
        }
    }

    // объём тот же: V2 масштабируется на (V·есть).sum()/(V2·есть).sum()
    let mut q = vec![0f64; n];
    for i in 0..n {
        q[i] = *v2.add(i) * есть_f[i];
    }
    let множитель = сумма(&vе, sum_cb) / максимум(сумма(&q, sum_cb), 1e-12);
    for i in 0..n {
        if есть_f[i] > 0.0 {
            *v2.add(i) = *v2.add(i) * множитель;
        } else {
            *v2.add(i) = v[i];
        }
    }

    // --- шов выравнивается: своя плёнка и лежащая рядом один слой
    if let Some(ш) = &щель {
        let рш = std::cmp::max(
            r,
            (2.0 * максимум(мениск0 * ширина, мениск1)).ceil() as usize,
        );
        let (y0, y1, x0, x1) = кадр_под(ш, h, w, 6 * рш).expect("щель не пуста");
        let hc = y1 - y0;
        let wc = x1 - x0;
        let m = hc * wc;

        let mut е = vec![0f64; m];
        let mut ч = vec![0u8; m];
        let mut старый = vec![0f64; m];
        let mut ш_кадр = vec![0u8; m];
        for y in 0..hc {
            for x in 0..wc {
                let i = y * wc + x;
                let база = (y0 + y) * w + x0 + x;
                е[i] = есть_f[база];
                ч[i] = if чужая.as_ref().unwrap()[база] != 0 && есть_f[база] == 0.0 { 1 } else { 0 };
                старый[i] = *v2.add(база);
                ш_кадр[i] = ш[база];
            }
        }

        let rк = std::cmp::max(1, рш / 2);
        let mut кр = vec![0u8; m];
        круг_в(&ш_кадр, hc, wc, 1.5 * рш as f64, &mut кр);
        let mut кр_f = vec![0f64; m];
        for i in 0..m {
            кр_f[i] = if кр[i] != 0 { 1.0 } else { 0.0 };
        }
        let mut сила = vec![0f64; m];
        box3(&кр_f, hc, wc, rк, &mut сила);
        for i in 0..m {
            сила[i] *= if е[i] > 0.0 || ч[i] != 0 { 1.0 } else { 0.0 };
        }

        let mut еч = vec![0f64; m];
        for i in 0..m {
            еч[i] = if е[i] > 0.0 || ч[i] != 0 { 1.0 } else { 0.0 };
        }
        let mut вес_еч = vec![0f64; m];
        box3(&еч, hc, wc, рш, &mut вес_еч);
        for i in 0..m {
            вес_еч[i] = максимум(вес_еч[i], 1e-6);
        }

        let mut u = vec![0f64; m];
        for y in 0..hc {
            for x in 0..wc {
                let i = y * wc + x;
                let база = (y0 + y) * w + x0 + x;
                u[i] = if е[i] > 0.0 {
                    старый[i]
                } else {
                    *рядом.add(база) * (ч[i] as f64)
                };
            }
        }
        let mut u3 = vec![0f64; m];
        box3(&u, hc, wc, рш, &mut u3);
        let mut uн = vec![0f64; m];
        for i in 0..m {
            uн[i] = u[i] + (u3[i] / вес_еч[i] - u[i]) * сила[i] * доля;
        }
        let mut сила_u = vec![0f64; m];
        for i in 0..m {
            сила_u[i] = сила[i] * u[i];
        }
        let ко = (сумма(&uн, sum_cb) - сумма(&u, sum_cb))
            / максимум(сумма(&сила_u, sum_cb), 1e-12);
        for i in 0..m {
            uн[i] = максимум(uн[i] - сила[i] * u[i] * ко, 0.0);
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
        let rц = std::cmp::max(r, round_py(ровно_тон * ширина) as usize);
        let (y0, y1, x0, x1) = кадр_под(&есть, h, w, rц).expect("есть не пуст");
        let hc = y1 - y0;
        let wc = x1 - x0;
        let m = hc * wc;

        let mut где = vec![0u8; m];
        let mut вес_ц = vec![0f64; m];
        let mut цв = vec![0f64; m * 3];
        let mut индексы = Vec::new();          // позиции `где == 1` в кадре (порядок numpy-массива)
        for y in 0..hc {
            for x in 0..wc {
                let i = y * wc + x;
                let база = (y0 + y) * w + x0 + x;
                где[i] = if есть_f[база] > 0.0 { 1 } else { 0 };
                вес_ц[i] = v[база] * есть_f[база];
                for j in 0..3 {
                    цв[i * 3 + j] = *color.add(база * 3 + j);
                }
                if где[i] != 0 {
                    индексы.push(i);
                }
            }
        }
        let ng = индексы.len();

        // `в_кс(цв[где])` — одним массивом, как движок (n = ng)
        let mut цв_массив = vec![0f64; ng * 3];
        for (k, &i) in индексы.iter().enumerate() {
            for j in 0..3 {
                цв_массив[k * 3 + j] = цв[i * 3 + j];
            }
        }
        let mut кс_массив = vec![0f64; ng * два];
        в_кс_массив(цв_массив.as_ptr(), ng, полос, vks_cb, кс_массив.as_mut_ptr());

        let mut кс = vec![0f64; два * m];
        for (k, &i) in индексы.iter().enumerate() {
            for c in 0..два {
                кс[c * m + i] = кс_массив[k * два + c] * вес_ц[i];
            }
        }
        let mut кс_кв = vec![0f64; два * m];
        box_ch2(&кс, два, hc, wc, rц, &mut кс_кв);
        let mut вес_кв = vec![0f64; m];
        box2(&вес_ц, hc, wc, rц, &mut вес_кв);

        // `из_кс(...)` — одним массивом
        let mut q_массив = vec![0f64; ng * два];
        for (k, &i) in индексы.iter().enumerate() {
            let знаменатель = максимум(вес_кв[i], 1e-9);
            for c in 0..два {
                q_массив[k * два + c] = кс_кв[c * m + i] / знаменатель;
            }
        }
        let mut ц_массив = vec![0f64; ng * 3];
        из_кс_массив(q_массив.as_ptr(), ng, полос, iks_cb, ц_массив.as_mut_ptr());

        for (k, &i) in индексы.iter().enumerate() {
            let y = i / wc;
            let x = i % wc;
            let база = (y0 + y) * w + x0 + x;
            let осталось = v[база] * (1.0 - доля);
            let пришло = максимум(*v2.add(база) - осталось, 0.0);
            let ден = максимум(осталось + пришло, 1e-12);
            for j in 0..3 {
                let своё = *color.add(база * 3 + j);
                *color.add(база * 3 + j) =
                    (своё * осталось + ц_массив[k * 3 + j] * пришло) / ден;
            }
        }

        // --- пигмент в шов: с обоих берегов своей краской
        if let Some(ш) = &щель {
            let (y0, y1, x0, x1) = кадр_под(ш, h, w, nn).expect("щель не пуста");
            let hc2 = y1 - y0;
            let wc2 = x1 - x0;
            let m2 = hc2 * wc2;

            let mut в_с = vec![0f64; m2];
            let mut в_ч = vec![0f64; m2];
            let mut инд_ш = Vec::new();
            for y in 0..hc2 {
                for x in 0..wc2 {
                    let i = y * wc2 + x;
                    let база = (y0 + y) * w + x0 + x;
                    в_с[i] = *v2.add(база) * (своя[база] as f64);
                    в_ч[i] = *рядом.add(база) * (чужая.as_ref().unwrap()[база] as f64);
                    if ш[база] != 0 {
                        инд_ш.push(i);
                    }
                }
            }
            let ns = инд_ш.len();
            let mut m_с = vec![0f64; m2];
            box1(&в_с, hc2, wc2, nn, &mut m_с);
            let mut m_ч = vec![0f64; m2];
            box1(&в_ч, hc2, wc2, nn, &mut m_ч);

            // ц_с/ц_ч: пигмент берегов, сглаженный по кадру и поделённый на толщину
            let mut цс3 = vec![0f64; 3 * m2];
            let mut цч3 = vec![0f64; 3 * m2];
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
            let mut скр = vec![0f64; crate::scratch_len(hc2, wc2, nn)];
            let mut бцс = vec![0f64; 3 * m2];
            каналы(цс3.as_ptr(), бцс.as_mut_ptr(), скр.as_mut_ptr(), 3, hc2, wc2, nn);
            let mut бцч = vec![0f64; 3 * m2];
            каналы(цч3.as_ptr(), бцч.as_mut_ptr(), скр.as_mut_ptr(), 3, hc2, wc2, nn);

            let mut цс_массив = vec![0f64; ns * 3];
            let mut цч_массив = vec![0f64; ns * 3];
            for (k, &i) in инд_ш.iter().enumerate() {
                for j in 0..3 {
                    цс_массив[k * 3 + j] = бцс[j * m2 + i] / максимум(m_с[i], 1e-9);
                    цч_массив[k * 3 + j] = бцч[j * m2 + i] / максимум(m_ч[i], 1e-9);
                }
            }
            // `в_кс(ц_с)` и `в_кс(ц_ч)` — массивами по ns, как движок
            let mut вкс_с = vec![0f64; ns * два];
            в_кс_массив(цс_массив.as_ptr(), ns, полос, vks_cb, вкс_с.as_mut_ptr());
            let mut вкс_ч = vec![0f64; ns * два];
            в_кс_массив(цч_массив.as_ptr(), ns, полос, vks_cb, вкс_ч.as_mut_ptr());

            // смесь: (в_кс(ц_с)·m_с + в_кс(ц_ч)·m_ч)/max(m_с+m_ч, 1e-9) — поэлементно, без сумм
            let mut смесь_массив = vec![0f64; ns * два];
            for (k, &i) in инд_ш.iter().enumerate() {
                let ден = максимум(m_с[i] + m_ч[i], 1e-9);
                for c in 0..два {
                    смесь_массив[k * два + c] =
                        (вкс_с[k * два + c] * m_с[i] + вкс_ч[k * два + c] * m_ч[i]) / ден;
                }
            }
            let mut rgb_массив = vec![0f64; ns * 3];
            из_кс_массив(смесь_массив.as_ptr(), ns, полос, iks_cb, rgb_массив.as_mut_ptr());
            for (k, &i) in инд_ш.iter().enumerate() {
                let y = i / wc2;
                let x = i % wc2;
                let база = (y0 + y) * w + x0 + x;
                for j in 0..3 {
                    *color.add(база * 3 + j) = rgb_массив[k * 3 + j];
                }
            }
            let _ = (цс3.as_ptr(), цч3.as_ptr());
        }
    }

    if щель.is_some() { 1 } else { 0 }
}
