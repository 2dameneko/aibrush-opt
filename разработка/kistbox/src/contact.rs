// contact.rs — ВЕСЬ цикл контактов мазка (`укладка.положить_мазок`, строки 2551…2642) одним
// вызовом.
//
// Почему одним вызовом: на мазок приходится ~1500 вызовов numpy по 30–60 чисел (`вал.перелив`,
// `вал.сойти`, `ноша.в_каплю`, `зажать`…), и это ~20 с листа — не математика, а накладные
// расходы вызова. Перенос по одному методу их не убирает (замерено дважды: +0,7 с и +0,0 с):
// расходы переезжают в ctypes-маршалинг. Здесь их нет вовсе: за мазок — один переход.
//
// Что перенесено — транскрипция `разработка/chain_step.py`, сверенная с движком ПОБИТОВО на 99
// реальных мазках (`разработка/verify_chain.py`, снимок `разработка/dump_chain.py`). Порядок
// операций повторяет numpy байт в байт: где движок складывает `(a + b) + c`, здесь так же; суммы
// вида `(подушка * k).sum()` — pairwise, как `np.sum` (`parная_сумма`); `clip` — со строгой
// семантикой numpy (`зажать`); `pow`/`exp` — из Си-рантайма, того же, что у numpy (свой
// `f64::powf` расходится в последний бит, а за ним и весь мазок).
//
// Имена полей — латиница (кириллица в `#[no_mangle]` ломает сборку, а путаница `к`/`k` в
// теле ядра стоила бы дня); напротив каждого — как оно называется в движке.
//
// Переносится только ЖИВОЙ путь цикла: `скупо`, `рвёт`, `загрузка`, `тонко`, `жилка`, `цепляет`,
// `стыки`, `обмен`, `мяг`, `жк`, `узкий_набор` при nr > 1 на обычном листе — None (снимок).
// Ожил любой из них — Python не зовёт ядро вовсе (проверка в `native.шаг_контакта`); сюда
// доходит только то, что ядро умеет, и возвращает 0.

use crate::{минимум, максимум, зажать, nosha_soyti_f64, nosha_v_kaplyu_f64, parная_сумма,
            val_pereliv_f64};

// numpy считает `x ** y` и `np.exp` вызовами Си-рантайма — берём их отт же, а не из std
extern "C" {
    fn pow(x: f64, y: f64) -> f64;
    fn exp(x: f64) -> f64;
}

/// Всё, что нужно шагу мазка: размеры, скаляры закона, пер-контактные массивы и состояние
/// `Ноша`/`Вал`/`Струи`. null — ветки нет (`s_dolya_k` null ⇔ `если струи is None`).
/// Константы закона передаёт Python: таблица физики живёт в движке и не должна молча разъезжаться
/// с тем, что записано здесь.
#[repr(C)]
pub struct Step {
    // размеры
    pub nc: usize,              // контактов
    pub nr: usize,              // гребней
    pub nband: usize,           // 2 * ПОЛОС (число каналов краски)
    // скаляры мазка
    pub w: f64,                 // ширина кисти в px
    pub ht: *const f64,         // Hг (nr,) — толщина на единицу касания: у гребней разная
    pub mt: f64,                // мт  — толщина мазка
    pub step: f64,              // шаг_к
    pub gusto: f64,             // густо
    pub alive: f64,             // живая
    pub krut: f64,              // круть
    pub bryushkom: f64,         // брюшком
    pub polnee: f64,            // полнее
    pub chistaya: u8,           // чистая
    pub odna: u8,               // одна (кисть в одну краску)
    pub ks_svoya_ryadami: u8,   // узкий_набор при nr == 1: ks_svоя рядами (Nc, nr, nband)
    // константы закона (`Ч._КАПЛЯ_УЗК…`, `_ПОДУШКА…`, `_СРАСТ…`)
    pub uz5: f64,
    pub uz10: f64,
    pub uz11: f64,
    pub uz12: f64,
    pub uz13: f64,
    pub uz14: f64,
    pub podushka0: f64,         // _ПОДУШКА_0
    pub podushka_hod: f64,      // _ПОДУШКА_ХОД
    pub porog_vt: f64,          // _ПОРОГ_ВТИР
    pub podushka_k: f64,        // _ПОДУШКА
    pub hod_vt: f64,            // _ХОД_ВТИР
    pub myagk_vt: f64,          // _МЯГК_ВТИР
    pub ostrovaya0: f64,        // Ч._ОСТРАЯ[0]
    pub tyanet0: f64,           // Ч._СРАСТ…: во сколько раз ноша тянет больше подобранного
    pub tyanet3: f64,
    pub derzhit: f64,           // Вал.держит
    pub val_v_kaplyu: f64,      // Вал.в_каплю
    pub shagov: f64,            // Ноша.шагов
    pub ravno: f64,             // Струи.равно
    // входы по контактам: (Nc, nr) | (Nc,) | (Nc, nr, nband)
    pub kas_k: *const f64,      // кас_к   — касание гребня
    pub otdacha: *const f64,    // отдача  — с нажимом
    pub rashod: *const f64,     // расход  — запаса на шаг
    pub syr_g: *const f64,      // сыр_г   — сырая краска под гребнями
    pub nazhim_vt: *const f64,  // нажим_вт
    pub nerovn: *const f64,     // неровн  — неравномерность запаса
    pub dobavka0: *const f64,   // добавка0
    pub rellef: *const f64,     // рельеф  — лежащего
    pub gustota: *const f64,    // густота
    pub sloy: *const f64,       // слой_от_нажима  (Nc,)
    pub otp: *const f64,        // отп     — отдача отпущенной кисти (Nc,)
    pub sryv: *const f64,       // срыв    (Nc,)
    pub uhodit: *const f64,     // уходит  — куда идёт ход (Nc, nr)
    pub ks_holsta: *const f64,  // кs_холста (Nc, nr, nband)
    pub legkaya: *const f64,    // лёгкая  (Nc,) — `_сытая_отдаёт`, только при живая > 0
    pub v_syrom: *const f64,    // в_сыром (Nc, nr) | null
    pub kray_beret: *const f64, // Край.берёт (Nc, nr) | null
    pub ks_svoya: *const f64,   // кs_своя (nr, nband) | (Nc, nr, nband)
    pub ks_krasok: *const f64,  // кs_красок (n, nr, nband) | null — при `одна` не нужен
    pub nomera: *const i64,     // номера  (Nc, nr)
    pub gr: *const i64,         // гр      (nr,)
    pub u_kraya_vt: *const f64, // у_края_вт (nr,)
    pub polnaya: *const f64,    // полная  (nr,) — ёмкость гребня
    // состояние кончика на входе (копируется) и на выходе
    pub kaplya: *const f64,     // капля   (nr,)
    pub ks_kapli: *const f64,   // кs_капли (nr, nband)
    pub zaryad: *const f64,     // заряд   (nr,)
    pub zaryad0: *const f64,    // заряд0  (nr,) — с чем гребень начал
    pub zapas_px: *const f64,   // запас_px (nr,)
    pub po_syromu: *const f64,  // по_сырому (nr,) — сколько гребень уже шёл по сырому
    pub po_holstu: *const f64,  // по_холсту (nr,)
    // ноша / вал / струи — меняются на месте, как в движке
    pub n_obem: *mut f64,
    pub n_ks: *mut f64,
    pub n_za_shag: *mut f64,
    pub n_sterto: *mut f64,
    pub n_vverh: *mut f64,
    pub n_vverh_ks: *mut f64,
    pub v_levo: *const u8,      // Вал.лево (bool по байту)
    pub v_shirina: *const f64,  // Вал.ширина (nr,) — вал считается на единицу длины гребня
    pub v_obem: *mut f64,       // Вал.объём (Nc, 2)
    pub v_ks: *mut f64,         // Вал.кs (Nc, 2, nband)
    pub s_dolya_k: *const f64,  // Струи.доля_к (Nc, nr) | null
    pub s_noshey: *mut f64,     // Струи.ношей (Nc, nr)
    pub s_v_syrom: *mut f64,    // Струи.в_сыром (Nc, nr)
    pub s_ks: *mut f64,         // Струи.кs (Nc, nr, nband)
    // выходы
    pub vuhod: *mut f64,        // Вых (Nc, nr)
    pub syt: *mut f64,          // Сыт (Nc, nr)
    pub sgus: *mut f64,         // Сгус (Nc, nr) — уже обнулён вызывающим
    pub vtir: *mut f64,         // Втир (Nc, nr) | null
    pub beret: *mut f64,        // берёт (Nc, nr) | null — правится на месте
    pub cv: *mut f64,           // Цв (Nc, nr, nband)
    pub kaplya_o: *mut f64,
    pub ks_kapli_o: *mut f64,
    pub zaryad_o: *mut f64,
    pub po_syromu_o: *mut f64,
    pub po_holstu_o: *mut f64,
    pub mesto_o: *mut f64,      // Струи.место — последнее значение
    /// сделать только первые N контактов (0 — все). Нужен, чтобы найти, НА КАКОМ контакте ядро
    /// расходится с движком: `probe_stop.py` сверяет состояние после N-го с поснимковым.
    pub stop: usize,
}

/// `x ** y` как numpy: у `npy_pow` есть быстрые ветки (0.5 → sqrt, 1, 2 → x*x, −1 → 1/x), и на
/// них ответ ТОЧНЫЙ, тогда как Си-рантаймный `pow` даёт последний бит иначе. Без этого шире
/// острия кисть (`степень` = 2) расходилась в `капле` на ULP.
#[inline]
unsafe fn степень_как_numpy(x: f64, y: f64) -> f64 {
    if y == 0.5 {
        if x < 0.0 { f64::NAN } else { pow(x, 0.5) }
    } else if y == 1.0 {
        x
    } else if y == 2.0 {
        x * x
    } else if y == -1.0 {
        1.0 / x
    } else {
        pow(x, y)
    }
}

/// Сверка с numpy: тот ли `pow`/`exp` даёт Си-рантайм, что и `np.power`/`np.exp` (probe_pow.py).
/// mode 0 — pow(x, y), mode 1 — exp(x).
#[no_mangle]
pub unsafe extern "C" fn pow_exp_f64(x: *const f64, y: *const f64, out: *mut f64,
                                     mode: usize, n: usize) {
    for i in 0..n {
        *out.add(i) = if mode == 0 { степень_как_numpy(*x.add(i), *y.add(i)) }
                     else { exp(*x.add(i)) };
    }
}

/// Один мазок: цикл по контактам. 0 — сделано; 2 — данных нет / ветка не та (Python сам делает).
#[no_mangle]
pub unsafe extern "C" fn contact_step_f64(p: *const Step) -> i32 {
    let p = &*p;
    let (nc, nr, б) = (p.nc, p.nr, p.nband);
    if nc == 0 || nr == 0 || б == 0 {
        return 2;
    }
    let (beretsya, вал, струи, ноша) = (!p.beret.is_null(), !p.v_obem.is_null(),
                                        !p.s_dolya_k.is_null(), !p.n_obem.is_null());
    if p.kas_k.is_null() || p.ht.is_null() || p.otdacha.is_null() || p.rashod.is_null()
        || p.nerovn.is_null()
        || p.dobavka0.is_null() || p.rellef.is_null() || p.gustota.is_null() || p.sloy.is_null()
        || p.otp.is_null() || p.sryv.is_null() || p.uhodit.is_null() || p.polnaya.is_null()
        || p.zapas_px.is_null() || p.kaplya.is_null() || p.ks_kapli.is_null()
        || p.zaryad.is_null() || p.zaryad0.is_null() || p.po_syromu.is_null()
        || p.po_holstu.is_null() || p.ks_svoya.is_null() || p.vuhod.is_null()
        || p.syt.is_null() || p.sgus.is_null() || p.cv.is_null() || p.kaplya_o.is_null()
        || p.ks_kapli_o.is_null() || p.zaryad_o.is_null() || p.po_syromu_o.is_null()
        || p.po_holstu_o.is_null() || p.mesto_o.is_null() {
        return 2;
    }
    if (струи || вал) && !ноша {
        return 2;                                   // `Вал.перелив`/`сойти` без ноши считают иначе
    }
    if beretsya && (p.syr_g.is_null() || p.nazhim_vt.is_null() || p.vtir.is_null()
        || p.u_kraya_vt.is_null() || p.ks_holsta.is_null()) {
        return 2;
    }
    if p.alive > 0.0 && p.legkaya.is_null() {
        return 2;                                   // `_сытая_отдаёт` не снята
    }
    if p.odna == 0 && (p.ks_krasok.is_null() || p.nomera.is_null() || p.gr.is_null()) {
        return 2;
    }

    // ── скаляры, готовые один раз на мазок ──────────────────────────────────────
    let ш = зажать(p.w / p.uz10 - 1.0, 0.0, 1.0);            // укладка._шире_острия(W)
    let порог = p.uz13 + (1.0 - p.uz13) * p.uz14 * p.bryushkom;
    let степень = 1.0 + (p.uz5 - 1.0) * ш;                    // показатель степени в `_сыт`
    let корм = 1.0 - (1.0 - порог) * ш;                       // делитель в `_сыт`
    let добавка_к = 1.0 - ((p.alive * ш) * p.uz12);
    let низ_плёнки = 0.45 * (1.0 - ((p.alive * ш) * p.uz11));
    let max_w = максимум(p.w, p.ostrovaya0);
    let (ход_сырого, ход_втира) = (5.0 * max_w, 10.0 * max_w);
    let (подушка_з, втир_сыр) = (0.9 * p.mt, 0.06 * p.mt);

    // ── рабочие буферы: аллокация один раз на мазок, в цикле — никаких ──────────
    let mut kaplya = vec![0.0f64; nr];
    let mut ks_kapli = vec![0.0f64; nr * б];
    let mut zaryad = vec![0.0f64; nr];
    let mut po_syromu = vec![0.0f64; nr];
    let mut po_holstu = vec![0.0f64; nr];
    let mut est = vec![0.0f64; nr];
    let mut syt_k = vec![0.0f64; nr];
    let mut svoya = vec![0.0f64; nr];
    let mut ks_s = vec![0.0f64; nr * б];
    let mut chuzhaya = vec![0.0f64; nr];
    let mut novaya = vec![0.0f64; nr];
    let mut ks_novaya = vec![0.0f64; nr * б];
    let mut m = vec![0.0f64; nr];
    let mut uhod = vec![0.0f64; nr];
    let mut podushka = vec![0.0f64; nr];
    let mut k = vec![0.0f64; nr];
    let mut ko = vec![0.0f64; nr];
    let mut vt = vec![0.0f64; nr];
    let mut syro_arg = vec![0.0f64; nr];
    let mut mesto = vec![0.0f64; nr];
    let mut out_ks = vec![0.0f64; nr * б];
    let mut out_uhod = vec![0.0f64; nr];
    let mut ks_ryad = vec![0.0f64; nr * б];
    let mut per = vec![0.0f64; nr];
    let mut kaplya2 = vec![0.0f64; nr];
    let mut ks2 = vec![0.0f64; nr * б];
    let mut pustoy = [0.0f64; 1];             // заглушка для ветки без ноши (нулевой срез)
    let pusto = pustoy.as_mut_ptr();
    let (obem, vverh, za_shag, sterto, vverh_ks, n_ks) = if ноша {
        (std::slice::from_raw_parts_mut(p.n_obem, nr),
         std::slice::from_raw_parts_mut(p.n_vverh, nr),
         std::slice::from_raw_parts_mut(p.n_za_shag, nr),
         std::slice::from_raw_parts_mut(p.n_sterto, nr),
         std::slice::from_raw_parts_mut(p.n_vverh_ks, nr * б),
         std::slice::from_raw_parts_mut(p.n_ks, nr * б))
    } else {
        (std::slice::from_raw_parts_mut(pusto, 0), std::slice::from_raw_parts_mut(pusto, 0),
         std::slice::from_raw_parts_mut(pusto, 0), std::slice::from_raw_parts_mut(pusto, 0),
         std::slice::from_raw_parts_mut(pusto, 0), std::slice::from_raw_parts_mut(pusto, 0))
    };

    std::ptr::copy_nonoverlapping(p.kaplya, kaplya.as_mut_ptr(), nr);
    std::ptr::copy_nonoverlapping(p.ks_kapli, ks_kapli.as_mut_ptr(), nr * б);
    std::ptr::copy_nonoverlapping(p.zaryad, zaryad.as_mut_ptr(), nr);
    std::ptr::copy_nonoverlapping(p.po_syromu, po_syromu.as_mut_ptr(), nr);
    std::ptr::copy_nonoverlapping(p.po_holstu, po_holstu.as_mut_ptr(), nr);

    let hг = std::slice::from_raw_parts(p.ht, nr);         // толщина на единицу касания, по гребням
    let polnaya = std::slice::from_raw_parts(p.polnaya, nr);
    let zapas_px = std::slice::from_raw_parts(p.zapas_px, nr);
    let zaryad0 = std::slice::from_raw_parts(p.zaryad0, nr);
    let a_podushki = p.polnee;

    for c in 0..nc {
        if p.stop != 0 && c >= p.stop {
            break;                                   // сверка по контактам (probe_stop.py)
        }
        std::ptr::copy_nonoverlapping(p.kas_k.add(c * nr), k.as_mut_ptr(), nr);
        let otp_c = *p.otp.add(c);
        for i in 0..nr {
            ko[i] = k[i] * otp_c;
        }
        let otdacha_c = *p.otdacha.add(c);
        let rashod_c = *p.rashod.add(c);
        // ── своя краска из запаса в каплю: `есть` — насколько кончик может кормить
        //    (`_узкая_краска` с `заряд=`; `рвёт`/`скупо` сюда не доходят — их проверяет Python)
        for i in 0..nr {
            let bylo = минимум(zaryad[i] * 2.5, 1.0);
            syt_k[i] = зажать(zaryad[i] / (zaryad0[i] * корм), 0.0, 1.0);
            syt_k[i] = степень_как_numpy(syt_k[i], степень);
            est[i] = if p.alive <= 0.0 { bylo } else { bylo + p.alive * (syt_k[i] - bylo) };
            est[i] = est[i] * зажать(2.2 - (1.2 * kaplya[i]) / polnaya[i], 0.0, 1.0);
        }
        if beretsya {
            // кончик идёт по подушке своей краски: до лежащей достаёт, когда нажим её продавил
            for i in 0..nr {
                podushka[i] = ((hг[i] * a_podushki) * (p.podushka0
                    - p.podushka_hod * зажать(po_holstu[i] / ход_сырого, 0.0, 1.0))) / подушка_з;
            }
            for i in 0..nr {
                per[i] = podushka[i] * k[i];
            }
            let общая = parная_сумма(&per) / максимум(parная_сумма(&k), 1e-6);
            let u_kraya = std::slice::from_raw_parts(p.u_kraya_vt, nr);
            let syr_g = std::slice::from_raw_parts(p.syr_g.add(c * nr), nr);
            let nazhim_c = *p.nazhim_vt.add(c);
            for i in 0..nr {
                podushka[i] = зажать((0.25 * podushka[i] + 0.75 * общая) * u_kraya[i], 0.0, 1.2);
                let porog = p.porog_vt + p.podushka_k * podushka[i]
                    - p.hod_vt * зажать(po_syromu[i] / ход_втира, 0.0, 1.0);
                let в = зажать((nazhim_c - porog) / p.myagk_vt, 0.0, 1.0);
                vt[i] = в * в * (3.0 - 2.0 * в);
                *p.vtir.add(c * nr + i) = vt[i];
                po_syromu[i] += (p.step * k[i]) * if syr_g[i] > 0.02 * p.mt { 1.0 } else { 0.0 };
                po_holstu[i] += p.step * k[i];
                let kray = if p.kray_beret.is_null() { 1.0 }
                           else { *p.kray_beret.add(c * nr + i) };
                let p_ryad = p.beret.add(c * nr + i);
                *p_ryad = *p_ryad * (otp_c * (vt[i] * kray));
                if !p.v_syrom.is_null() {
                    est[i] = est[i] * (1.0 - (1.0 - *p.v_syrom.add(c * nr + i)) * vt[i]);
                }
            }
        }
        // ── сколько своей краски приходит на гребень за шаг (`_сыт` — тот же, что в `есть`)
        let baza = otdacha_c * p.step;
        let leggkaya_c = if p.legkaya.is_null() { 0.0 } else { *p.legkaya.add(c) };
        for i in 0..nr {
            let s = (hг[i] * baza) * ko[i];
            let s = s * est[i];
            svoya[i] = if p.alive > 0.0 { s * exp(-leggkaya_c * syt_k[i]) } else { s * 1.0 };
        }
        // ── цвет своей краски: `кс_своя` | `кс_своя[c]` | `кс_красок[номера[c], гр]`
        for i in 0..nr {
            for т in 0..б {
                let o = i * б + т;
                ks_s[o] = if p.odna != 0 {
                    *p.ks_svoya.add(o)
                } else if p.ks_svoya_ryadami != 0 {
                    *p.ks_svoya.add((c * nr + i) * б + т)
                } else {
                    let н = *p.nomera.add(c * nr + i) as usize;
                    let г = *p.gr.add(i) as usize;
                    *p.ks_krasok.add((н * nr + г) * б + т)
                };
            }
        }
        for i in 0..nr {
            let трата = (((rashod_c * p.step) * ko[i]) * est[i]) / zapas_px[i];
            zaryad[i] = максимум(zaryad[i] - трата, 0.0);
        }
        // ── что на кончике после прихода своей (+ подобранной с холста) краски
        if beretsya {
            let ryad = std::slice::from_raw_parts_mut(p.beret.add(c * nr), nr);
            for i in 0..nr {
                ryad[i] = if p.chistaya != 0 { ryad[i] / f64::INFINITY }
                          else { ryad[i] / (1.0 + (0.3 * kaplya[i]) / polnaya[i]) };
            }
            if струи {
                // `Струи.вмещает`: ношей — сколько сойдёт в струи гребня за срок ноши
                let dolya = std::slice::from_raw_parts(p.s_dolya_k.add(c * nr), nr);
                for i in 0..nr {
                    mesto[i] = максимум(p.shagov * dolya[i] * (hг[i] * p.step) - obem[i], 0.0);
                    ryad[i] = ryad[i] * (1.0 - dolya[i]);
                }
                // `Ноша.из_запаса`: своя идёт из запаса вместе с тем, что ушло в него с холста
                for i in 0..nr {
                    let запас = hг[i] * zapas_px[i] * zaryad[i];
                    let g = vverh[i] / максимум(vverh[i] + запас, 1e-12);
                    for т in 0..б {
                        let o = i * б + т;
                        ks_s[o] = ks_s[o] * (1.0 - g) + vverh_ks[o] * g;
                    }
                    vverh[i] = vverh[i] - минимум(g * svoya[i], vverh[i]);
                }
            }
            for i in 0..nr {
                chuzhaya[i] = ryad[i] * k[i] * p.step;
                novaya[i] = (kaplya[i] + svoya[i]) + chuzhaya[i];
            }
            if вал {
                val_pereliv_f64(novaya.as_mut_ptr(), polnaya.as_ptr(), chuzhaya.as_mut_ptr(),
                                p.ks_holsta.add(c * nr * б),
                                if струи { mesto.as_ptr() } else { std::ptr::null() },
                                obem.as_mut_ptr(), n_ks.as_mut_ptr(), za_shag.as_mut_ptr(),
                                vverh.as_mut_ptr(), vverh_ks.as_mut_ptr(),
                                p.v_levo, p.v_obem.add(c * 2), p.v_ks.add(c * 2 * б),
                                p.shagov, p.tyanet0, p.derzhit, p.val_v_kaplyu, p.v_shirina,
                                nr, б);
            }
            for i in 0..nr {
                let знаменатель = максимум(novaya[i], 1e-12);
                for т in 0..б {
                    let o = i * б + т;
                    // движок ЗДЕСЬ ДЕЛИТ (`/ np.maximum(новая, 1e-12)`), а не умножает на
                    // обратное: на этом расходились ровно один ULP в 73 каналах из 144
                    ks_novaya[o] = (((ks_kapli[o] * kaplya[i]) + (ks_s[o] * svoya[i]))
                        + (*p.ks_holsta.add((c * nr + i) * б + т) * chuzhaya[i])) / знаменатель;
                }
            }
        } else {
            for i in 0..nr {
                novaya[i] = kaplya[i] + svoya[i];
                let знаменатель = максимум(novaya[i], 1e-12);
                for т in 0..б {
                    let o = i * б + т;
                    ks_novaya[o] = ((ks_kapli[o] * kaplya[i]) + (ks_s[o] * svoya[i]))
                        / знаменатель;
                }
            }
        }
        // пустой кончик краску не меняет; `М.делят(мяг=None, …)` = без изменений, т.е. с этой
        // строки капля — уже `новая`: и `m`, и `Вых` считаются по ней
        for i in 0..nr {
            let жива = novaya[i] > 1e-9;
            for т in 0..б {
                let o = i * б + т;
                if жива {
                    ks_kapli[o] = ks_novaya[o];
                }
            }
        }
        for i in 0..nr {
            kaplya[i] = novaya[i];
        }
        // ── насколько сплошь и толсто кладёт гребень
        for i in 0..nr {
            let rvetsya = 1.0 - (0.8 * p.gusto) * зажать(zaryad[i] / 0.6, 0.0, 1.0);
            let нер = *p.nerovn.add(c * nr + i);
            let доб = *p.dobavka0.add(c * nr + i);
            let рельеф = *p.rellef.add(c * nr + i);
            let база = (kaplya[i] / polnaya[i]) * (1.0 + (нер - 1.0) * rvetsya);
            let всё = база + ((доб * добавка_к) + (рельеф * rvetsya));
            m[i] = зажать(всё * p.krut, 0.0, 1.0);
            *p.syt.add(c * nr + i) = if p.chistaya != 0 { 0.0 } else { m[i] };
            let plёнка = зажать(kaplya[i] / polnaya[i], низ_плёнки, 1.6);
            let v = (hг[i] * plёнка)
                * (*p.gustota.add(c * nr + i) * *p.sloy.add(c));
            *p.vuhod.add(c * nr + i) = v;
            uhod[i] = v * ((p.step * ko[i]) * m[i]);
            uhod[i] = минимум(uhod[i], kaplya[i]);
            for т in 0..б {
                let o = i * б + т;
                let значение = ks_kapli[o];
                ks_ryad[o] = значение;
                *p.cv.add((c * nr + i) * б + т) = значение;
            }
        }
        // ── подобранное сходит с кончика первым (ноша)
        if вал && ноша {
            let syr_g = std::slice::from_raw_parts(p.syr_g.add(c * nr), nr);
            for i in 0..nr {
                syro_arg[i] = *p.vtir.add(c * nr + i) * зажать(syr_g[i] / втир_сыр, 0.0, 1.0);
            }
            let (d, no, vs, sks, ravno) = if струи {
                (p.s_dolya_k.add(c * nr), p.s_noshey.add(c * nr), p.s_v_syrom.add(c * nr),
                 p.s_ks.add(c * nr * б), p.ravno)
            } else {
                (std::ptr::null(), std::ptr::null_mut(), std::ptr::null_mut(),
                 std::ptr::null_mut(), 1.0)
            };
            nosha_soyti_f64(uhod.as_ptr(), ks_ryad.as_ptr(), syro_arg.as_ptr(),
                            obem.as_mut_ptr(), za_shag.as_mut_ptr(), n_ks.as_ptr(),
                            sterto.as_mut_ptr(), d, no, vs, sks, ravno, p.tyanet3,
                            out_ks.as_mut_ptr(), out_uhod.as_mut_ptr(), nr, б);
            for i in 0..nr {
                uhod[i] = out_uhod[i];
                for т in 0..б {
                    *p.cv.add((c * nr + i) * б + т) = out_ks[i * б + т];
                }
            }
        }
        for i in 0..nr {
            kaplya[i] = kaplya[i] - uhod[i];
        }
        if струи {
            // несошедшая в струи ноша мешается в каплю: `в_каплю` читает каплю и после записи
            // нового объёма, поэтому выход — в отдельные буферы
            nosha_v_kaplyu_f64(kaplya.as_ptr(), ks_kapli.as_ptr(), obem.as_ptr(),
                               sterto.as_mut_ptr(), n_ks.as_ptr(), kaplya2.as_mut_ptr(),
                               ks2.as_mut_ptr(), nr, б);
            std::ptr::copy_nonoverlapping(kaplya2.as_ptr(), kaplya.as_mut_ptr(), nr);
            std::ptr::copy_nonoverlapping(ks2.as_ptr(), ks_kapli.as_mut_ptr(), nr * б);
        }
        // ── на отрыве часть капли остаётся на кончике
        let sryv_c = *p.sryv.add(c);
        if sryv_c > 0.0 && p.chistaya == 0 {
            for i in 0..nr {
                let сг = kaplya[i] * (*p.uhodit.add(c * nr + i) * sryv_c);
                let o = p.sgus.add(c * nr + i);
                *o = *o + сг;
                kaplya[i] = kaplya[i] - сг * otp_c;
            }
        }
    }

    std::ptr::copy_nonoverlapping(kaplya.as_ptr(), p.kaplya_o, nr);
    std::ptr::copy_nonoverlapping(ks_kapli.as_ptr(), p.ks_kapli_o, nr * б);
    std::ptr::copy_nonoverlapping(zaryad.as_ptr(), p.zaryad_o, nr);
    std::ptr::copy_nonoverlapping(po_syromu.as_ptr(), p.po_syromu_o, nr);
    std::ptr::copy_nonoverlapping(po_holstu.as_ptr(), p.po_holstu_o, nr);
    std::ptr::copy_nonoverlapping(mesto.as_ptr(), p.mesto_o, nr);
    0
}
