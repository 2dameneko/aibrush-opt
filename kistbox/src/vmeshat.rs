// vmeshat.rs — `укладка._вмешать(V, вмешано, ц_нов, Cо, eps)` целиком, 1-в-1 с numpy.
//
// Что здесь (укладка.py:548):
//   M = V if вмешано is None else V + вмешано
//   ц_верх = ц_нов (или его копия, когда вмешано)
//   смесь = вмешано > 1e-5                          (маска, по пикселям)
//   доля_нов = V[смесь] / (M[смесь] + eps)          (n,)
//   ц_верх[смесь] = из_кс(в_кс(Cо[смесь])·(1−доля) + в_кс(ц_нов[смесь])·доля)
//
// Побитовость: все шаги поэлементны (нет сумм), но в_кс/из_кс — BLAS numpy, порядок зависит от
// размера (gemv для n=1, dgemm для n≥2 — `probe_vks_bulk.py`). Поэтому цвет — колбэками numpy тех
// же массивов. Копий выхода нет: пишем M, ц_верх на месте вызывающего.
//
// Ответ: 1 — было «вмешано» (маска не пуста), 0 — нет.

/// Колбэки цвета (как в rovnyat.rs): `в_кс` rgb (n,3) → кс (n,2·полос), `из_кс` кс (n,2·полос) → rgb (n,3).
type VksFn = extern "C" fn(*const f64, usize, usize, *mut f64);
type IksFn = extern "C" fn(*const f64, usize, usize, *mut f64);

/// `укладка._вмешать`: `m` — (h,w) in/out, `цвет` — (h,w,3) in/out.
#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub unsafe extern "C" fn vmeshat_f64(
    v: *const f64,           // V (h, w)
    вм: *const f64,          // вмешано (h, w) или NULL
    ц_нов: *const f64,       // ц_нов (h, w, 3)
    cо: *const f64,          // Cо (h, w, 3)
    h: usize,
    w: usize,
    eps: f64,
    m: *mut f64,             // M (h, w) — ответ (может быть v, если вм NULL)
    цвет: *mut f64,          // ц_верх (h, w, 3) — ответ
    полос: usize,
    vks_cb: *const (),
    iks_cb: *const (),
) -> i32 {
    let n = h * w;
    let два = 2 * полос;

    // M = V + вмешано (или просто V)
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

    // смесь: вмешано > 1e-5; собрать индексы (порядок numpy — по флат)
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

    // доля_нов = V[смесь] / (M[смесь] + eps)
    let mut доля = vec![0f64; ns];
    for (k, &i) in индексы.iter().enumerate() {
        доля[k] = *v.add(i) / (*m.add(i) + eps);
    }

    // в_кс(Cо[смесь]) и в_кс(ц_нов[смесь]) — одним массивом (как движок), n = ns
    let mut cо_мас = vec![0f64; ns * 3];
    let mut цн_мас = vec![0f64; ns * 3];
    for (k, &i) in индексы.iter().enumerate() {
        for j in 0..3 {
            cо_мас[k * 3 + j] = *cо.add(i * 3 + j);
            цн_мас[k * 3 + j] = *ц_нов.add(i * 3 + j);
        }
    }
    let mut кс_с = vec![0f64; ns * два];
    let mut кс_н = vec![0f64; ns * два];
    let f: VksFn = std::mem::transmute(vks_cb);
    f(cо_мас.as_ptr(), ns, полос, кс_с.as_mut_ptr());
    f(цн_мас.as_ptr(), ns, полос, кс_н.as_mut_ptr());

    // смесь: в_кс(Cо)·(1−доля) + в_кс(ц_нов)·доля
    let mut смесь = vec![0f64; ns * два];
    for (k, _) in индексы.iter().enumerate() {
        let d = доля[k];
        let од = 1.0 - d;
        for c in 0..два {
            смесь[k * два + c] = кс_с[k * два + c] * од + кс_н[k * два + c] * d;
        }
    }

    // из_кс(смесь) — одним массивом
    let mut rgb = vec![0f64; ns * 3];
    let g: IksFn = std::mem::transmute(iks_cb);
    g(смесь.as_ptr(), ns, полос, rgb.as_mut_ptr());

    // ц_верх[смесь] = rgb
    for (k, _) in индексы.iter().enumerate() {
        for j in 0..3 {
            *цвет.add(индексы[k] * 3 + j) = rgb[k * 3 + j];
        }
    }
    1
}
