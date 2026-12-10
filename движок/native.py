"""Нативные ядра движка «Кисть» на Rust (crate `kistbox`) — замена горячих функций.

Правило простое и не обсуждается: **каждая замена побитово совпадает с оригиналом**. Ядро пишется
с тем же порядком операций и тем же типом, что numpy-код движка, и это проверяется не «на глаз», а
`np.array_equal` на настоящих вызовах (`ПРОВЕРКА=1`).

Замеры (лист 1400 px, этапы 1234, профиль полный) — см. `SPEED.md`.

Что здесь есть:

| движок | ядро | что это |
|---|---|---|
| `укладка._коробка` | `box_one_*` | среднее по квадрату (2r+1)² накопленными суммами |
| `укладка._коробка_цвет` | `box_channels_*` | то же для поля (каналы, H, W) |
| `укладка._брызги_разом` | `splat9_f64` | раскладка отсчётов ядром 3×3 на сетку вдвое мельче, для K полей; путь по-умолчанию — `stroke_splat_run_f64` (то же окном по рамке следа, побитово равно, ×1.5–2); та же рамка кормит `tail_window` (П13: хвост мазка окном, `укладка.МАЗОК_ХВОСТ`) |
| `укладка._размыть` | `blur121_f64` | [1 2 1]/4 по обеим осям, `раз` проходов |
| `краска.в_кс` | `clip_f64` + `ks_in_f64` | пигментное состояние (Кубелка–Мунк), вперёд |
| `краска.из_кс` | `ks_mid_f64` + `clip_f64` | то же, обратно |
| `срастание.Вал.сойти` | `nosha_soyti_f64` | ноша сходит с кончика: в струи, потом на гребень |
| `срастание.Ноша.в_каплю` | `nosha_v_kaplyu_f64` | несошедшая ноша вмешана в каплю |
| `срастание.Струи.в_плёнку` | `plenka_f64` | плёнка струй по отсчётам: своей краски в струе нет, там ноша |

Как пользоваться:

    import native
    native.поставить()            # подменить всё, что можно
    native.поставить(только=('брызги',))   # или по частям
    native.отчёт()                # сколько вызовов, сколько совпало

Переменные окружения: `KISTBOX_DLL` — путь к библиотеке, `KIST_F32=1` — свёртки во float32
(ещё ×1,9 к ядру, ошибка 5·10⁻⁷ относительных при допуске движка 1·10⁻⁴), `NATIVE_ПРОВЕРКА=1` —
считать и оригинал, и нативное, сверять `np.array_equal` (медленно, для тестов).
"""
import ctypes
import os
import sys
import threading

import numpy as np

try:                                   # GPU-ветка (KIST_GPU=1); без флага модуль молчит
    import gpu as _gpu
except ImportError:
    _gpu = None

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
DLL = os.environ.get('KISTBOX_DLL') or os.path.normpath(os.path.join(
    ЗДЕСЬ, '..', 'kistbox', 'target', 'release', 'kistbox.dll'))

Ф32 = os.environ.get('KIST_F32') == '1'
ПРИБЛ = os.environ.get('KIST_ПРИБЛ') or ''   # П15: 'f32' | 'iir' — приближённое `_ровнять` (f32-поля, IIR-свёртка); снят — путь не тронут
# П15: какие ядра реально брать при KIST_ПРИБЛ (пусто = все). Для локализации и для
# приёмки «одно ядро за раз»: KIST_ПРИБЛ_МИНУС=разровнять,сплошь
ПРИБЛ_МИНУС = {с.strip() for с in (os.environ.get('KIST_ПРИБЛ_МИНУС') or '').split(',')
               if с.strip()}


def _приближаем(имя):
    return ПРИБЛ == 'f32' and имя not in ПРИБЛ_МИНУС

ПРОВЕРКА = os.environ.get('NATIVE_ПРОВЕРКА') == '1'
П = {}                       # константы движка, которые просят ядра (заполняет `поставить`)
_БАЗИС32 = _ОБРАТНО32 = None # f32-матрицы K/S для П15-ядер (заполняет `поставить`)

_все = [ctypes.c_size_t] * 3
_тройной = [ctypes.c_void_p] * 3 + [ctypes.c_size_t] * 3
_каналы = [ctypes.c_void_p] * 3 + [ctypes.c_size_t] * 4

б = ctypes.CDLL(DLL)
б.scratch_len.argtypes = _все
б.scratch_len.restype = ctypes.c_size_t
б.splat_scratch_len.argtypes = _все
б.splat_scratch_len.restype = ctypes.c_size_t
for _им in ('box_one_f32', 'box_one_f64', 'box_triple_f32', 'box_triple_f64'):
    f = getattr(б, _им)
    f.argtypes = _тройной
    f.restype = None
for _им in ('box_channels_f32', 'box_channels_f64', 'box_channels2_f32', 'box_channels2_f64'):
    f = getattr(б, _им)
    f.argtypes = _каналы
    f.restype = None
б.splat9_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
                         ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p,
                         ctypes.c_void_p]
б.splat9_f64.restype = ctypes.c_size_t
# П10: тот же шаг сплота окном по рамке следа (`kistbox/src/stroke_run.rs`) + П13
# (хвост мазка тем же окном). П16 (03.12): это путь по-умолчанию — листы и журналы
# побитово те же (гейды G0/G2/G3/G5), wall −2.2…−3.9 %; старый `splat9_f64`-
# путь остаётся по KIST_SPLAT_RUN=0.
SPLAT_RUN = os.environ.get('KIST_SPLAT_RUN', '1') != '0'        # П16: путь по-умолчанию с 03.12
б.stroke_splat_scratch.argtypes = [ctypes.c_size_t] * 3
б.stroke_splat_scratch.restype = ctypes.c_size_t
б.stroke_splat_run_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                   ctypes.c_size_t, ctypes.c_size_t, ctypes.c_void_p,
                                   ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p,
                                   ctypes.c_void_p]
б.stroke_splat_run_f64.restype = ctypes.c_size_t
СПЛОТ_ОКНО = None      # последняя рамка окна, i64[4] (x0, y0, x1, y1) px кадра мазка; фундамент этапа 3
б.blur121_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                          ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]
б.blur121_f64.restype = None
# П15: f32-варианты плотных ядер + рекурсивная гауссиана (`kistbox/src/approx.rs`, `gauss.rs`).
# Пути за KIST_ПРИБЛ; старый dll без этих экспортов — просто None, путь по-старому.
_вп, _sz, _f64, _f32 = (ctypes.c_void_p, ctypes.c_size_t, ctypes.c_double, ctypes.c_float)
_РОВ_f32_ат = [_вп] * 3 + [_sz] * 2 + [_f64] * 3 + [_вп] * 5 + [_f64] * 6 + [_sz] + \
    [_f64] * 3 + [_вп] * 2
for _им in ('rovnyat_f32', 'rovnyat_iir_f32'):
    _f = getattr(б, _им, None)
    if _f is not None:
        _f.argtypes = _РОВ_f32_ат
        _f.restype = ctypes.c_int
for _им, _ат, _рт in (
        ('gauss_iir_f32', [_вп] * 3 + [_sz] * 2 + [_f32], None),
        ('gauss_iir_ch_f32', [_вп] * 3 + [_sz] * 3 + [_f32], None),
        ('gauss_scratch_len', [_sz, _sz, _f32], _sz),
        ('gauss_kernel_f32', [_вп, _sz, _f32], None),
        ('gauss_pad_len', [_f32], _sz),
        ('razrownyat_f32', [_sz] * 2 + [_вп] * 8 + [_f64] + [ctypes.c_int32] * 2 +
         [_f64] * 3 + [_вп] * 5, ctypes.c_int),
        ('razrownyat_scratch_f32', [_sz] * 2, _sz),
        ('vmeshat_f32', [_вп] * 4 + [_sz] * 2 + [_f64] + [_вп] * 2 + [_sz] + [_вп] * 2 +
         [_f64] * 3, ctypes.c_int),
        ('spolsh_f32', [_вп] * 6 + [_sz] + [_вп] * 5 + [_sz] * 4 + [_f64] * 2 + [_sz],
         ctypes.c_int)):
    _f = getattr(б, _им, None)
    if _f is not None:
        _f.argtypes = _ат
        _f.restype = _рт
б.clip_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                       ctypes.c_double, ctypes.c_double]
б.clip_f64.restype = None
б.ks_in_f64.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
                        ctypes.c_double, ctypes.c_double, ctypes.c_void_p]
б.ks_in_f64.restype = None
б.ks_mid_f64.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
                         ctypes.c_double, ctypes.c_void_p]
б.ks_mid_f64.restype = None
б.nosha_soyti_f64.argtypes = ([ctypes.c_void_p] * 11 + [ctypes.c_double, ctypes.c_double]
                             + [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t])
б.nosha_soyti_f64.restype = None
б.nosha_v_kaplyu_f64.argtypes = [ctypes.c_void_p] * 7 + [ctypes.c_size_t, ctypes.c_size_t]
б.nosha_v_kaplyu_f64.restype = None
б.val_pereliv_f64.argtypes = [ctypes.c_void_p] * 13 + [ctypes.c_double] * 4 + \
                             [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t]
б.val_pereliv_f64.restype = None
б.set_threads.argtypes = [ctypes.c_size_t]
б.set_threads.restype = None

б.parnaya_summ_f64.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
б.parnaya_summ_f64.restype = ctypes.c_double
б.rovnyat_f64.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
    ctypes.c_double, ctypes.c_double, ctypes.c_double,
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
    ctypes.c_double, ctypes.c_size_t, ctypes.c_double, ctypes.c_double, ctypes.c_double,
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
]
б.rovnyat_f64.restype = ctypes.c_int
б.noise_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
                       ctypes.c_double]
б.noise_f64.restype = None
б.vmeshat_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
                        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                        ctypes.c_void_p, ctypes.c_void_p]
б.vmeshat_f64.restype = ctypes.c_int
б.spolsh_f64.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
    ctypes.c_double, ctypes.c_double, ctypes.c_void_p,
]
б.spolsh_f64.restype = ctypes.c_int
б.ton_borozdy_f64.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
    ctypes.c_double, ctypes.c_double,
    ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_void_p,
    ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_void_p,
]
б.ton_borozdy_f64.restype = None
б.plenka_f64.argtypes = [ctypes.c_void_p] * 15 + [ctypes.c_size_t] * 5 + [ctypes.c_void_p] * 4
б.plenka_f64.restype = ctypes.c_int
б.tail_valik_f64.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
                             ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                             ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
                             ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                             ctypes.c_double, ctypes.c_double, ctypes.c_double,
                             ctypes.c_uint8, ctypes.c_uint8, ctypes.c_double,
                             ctypes.c_void_p, ctypes.c_void_p]
б.tail_valik_f64.restype = ctypes.c_int
б.tail_zona_f64.argtypes = [ctypes.c_void_p] * 5 + [ctypes.c_size_t] * 2 + \
    [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
     ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
б.tail_zona_f64.restype = ctypes.c_int
б.tail_osel_f64.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_void_p,
                            ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
                            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                            ctypes.c_double, ctypes.c_uint8, ctypes.c_void_p,
                            ctypes.c_void_p, ctypes.c_void_p]
б.tail_osel_f64.restype = ctypes.c_int
б.tail_somknut_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                               ctypes.c_size_t, ctypes.c_size_t,
                               ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_int64]
б.tail_somknut_f64.restype = None
б.stroke_tail_f64.argtypes = [ctypes.c_void_p]
б.stroke_tail_f64.restype = ctypes.c_int
_ПРОСВЕТ_ИН = ([ctypes.c_void_p] * 9 + [ctypes.c_size_t] * 4 + [ctypes.c_double] * 3
               + [ctypes.c_void_p] * 9)
б.prosvet_init_f64.argtypes = _ПРОСВЕТ_ИН
б.prosvet_init_f64.restype = ctypes.c_int
б.prosvet_otkryt_f64.argtypes = [ctypes.c_void_p] * 3 + [ctypes.c_size_t] * 2 + \
    [ctypes.c_void_p] * 6 + [ctypes.c_size_t] * 4 + \
    [ctypes.c_double] * 3 + [ctypes.c_int32] + [ctypes.c_void_p] * 2
б.prosvet_otkryt_f64.restype = ctypes.c_int
б.prosvet_v_rast_f64.argtypes = [ctypes.c_void_p] * 4 + [ctypes.c_size_t] + \
    [ctypes.c_void_p] * 12 + [ctypes.c_int32] + [ctypes.c_size_t] * 3 + \
    [ctypes.c_void_p] + [ctypes.c_int32] + [ctypes.c_void_p] * 2 + [ctypes.c_double] * 3
б.prosvet_v_rast_f64.restype = ctypes.c_int64
б.val_v_rast_f64.argtypes = [ctypes.c_void_p] * 4 + [ctypes.c_size_t] + \
    [ctypes.c_void_p] * 6 + [ctypes.c_size_t] * 2 + [ctypes.c_double] * 2
б.val_v_rast_f64.restype = ctypes.c_int64
б.razrownyat_f64.argtypes = [ctypes.c_size_t] * 2 + [ctypes.c_void_p] * 8 + [ctypes.c_double] + \
    [ctypes.c_int32] * 2 + [ctypes.c_double] * 3 + [ctypes.c_void_p] * 5
б.razrownyat_f64.restype = ctypes.c_int
б.razrownyat_scratch.argtypes = [ctypes.c_size_t] * 2
б.razrownyat_scratch.restype = ctypes.c_size_t
б.cvet_po_grebnyam_f64.argtypes = [ctypes.c_void_p] * 9 + [ctypes.c_size_t] * 5 + \
    [ctypes.c_void_p]
б.cvet_po_grebnyam_f64.restype = ctypes.c_int
б.frame_u8.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
                       ctypes.c_void_p]
б.frame_u8.restype = ctypes.c_int
б.circle_u8.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
                        ctypes.c_void_p]
б.circle_u8.restype = None
б.flood_u8.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
                       ctypes.c_size_t, ctypes.c_void_p]
б.flood_u8.restype = None
б.meniscus_u8.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
                          ctypes.c_void_p]
б.meniscus_u8.restype = None
б.holes_u8.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
                       ctypes.c_void_p]
б.holes_u8.restype = ctypes.c_int
б.seam_u8.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                      ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double, ctypes.c_void_p]
б.seam_u8.restype = ctypes.c_int

assert б.ping() == 7, 'это не kistbox.dll: ' + DLL

# --------------------------------------------------------------- буферы (только растут)
# Ните-локальные: при нитях (этап 8 и полосы) общий `_пул` стал бы гонкой, и побитовость
# поехала бы молча — два потока запишут в один scratch. Каждая нить получает свой пул.
_пул_местный = threading.local()


def _пул():
    с = getattr(_пул_местный, 'пул', None)
    if с is None:
        с = _пул_местный.пул = {}
    return с


def _буфер(длина, тип=np.float64, метка=''):
    """Буфер на (тип, метка), а не «на каждую длину»: рамка от мазка к мазку меняется, и кэш по длине
    аллоцировал бы мегабайты на каждый вызов (это уже съело треть выигрыша в первом замере).
    Метка нужна там, где одновременно живут два буфера (`_размыть`) — иначе они были бы одним."""
    ключ = (тип, метка)
    п = _пул()
    с = п.get(ключ)
    if с is None or с.size < длина:
        с = п[ключ] = np.empty(int(длина * 1.25) + 4096, тип)
    return с


def _у(a):
    return ctypes.c_void_p(a.ctypes.data)


def _суффикс(тип):
    return 'f32' if тип == np.float32 else 'f64'


# --------------------------------------------------------------- сверки
_счёт = {}


def _расхождение(a, b):
    """насколько разошлись два значения, в единицах результата. Срезы (`_рамка`) и прочие не-числа
    числами не измеряются — для них 0, их равенство проверяет отдельное сравнение."""
    if (isinstance(a, np.ndarray) and isinstance(b, np.ndarray)
            and a.dtype.kind in 'fiub' and b.dtype.kind in 'fiub'):
        return float(np.abs(np.asarray(a, np.float64) - np.asarray(b, np.float64)).max())
    return 0.0


def _равно(a, b):
    """равенство элемента результата. Для срединов `np.array_equal` врёт: он сравнивает объекты и
    возвращает True на РАЗНЫХ срезах (`slice(2,9)` против `slice(2,8)`), поэтому средины сверяют `==`.
    Кортежи (у мазка ответ — кортеж чисел и массивов разной формы) свёртываются поэлементно:
    `np.shape` на них строит прямоугольник и падает на разноформенных частях."""
    if isinstance(a, slice) or isinstance(b, slice):
        return a == b
    if isinstance(a, tuple) or isinstance(b, tuple):
        return (isinstance(a, tuple) and isinstance(b, tuple) and len(a) == len(b)
                and all(_равно(x, y) for x, y in zip(a, b)))
    try:
        return np.shape(a) == np.shape(b) and np.array_equal(a, b)
    except Exception:
        return type(a) is type(b) and bool(a == b)


def _сверка(имя, наше, эталон, арг):
    """Побитовая сверка результата с оригиналом; при расхождении — печатаем и считаем.

    Результат бывает не массивом: `_рамка` возвращает кортеж срединов, а на пустой маске — None
    (`укладка:256`); None возвращает и ядро, когда отказывается от вызова. На первом же пустом
    кадре мазка проверка об этом спотыкалась (AttributeError на None, потом TypeError на срезе).
    """
    с = _счёт.setdefault(имя, [0, 0])           # [вызовов, несовпало]
    с[0] += 1
    if наше is None or эталон is None:
        ок = наше is None and эталон is None    # отказ ядра = и у Python должен быть None
        макс = 0.0
    elif isinstance(эталон, (list, tuple)):
        ок = len(эталон) == len(наше) and all(_равно(a, b) for a, b in zip(наше, эталон))
        макс = max((_расхождение(a, b) for a, b in zip(наше, эталон)), default=0.0)
    else:
        ок = (getattr(наше, 'shape', None) == getattr(эталон, 'shape', None)
              and getattr(наше, 'dtype', None) == getattr(эталон, 'dtype', None)
              and _равно(наше, эталон))
        макс = _расхождение(наше, эталон)
    if not ок:
        с[1] += 1
        if с[1] <= 3:
            print('!! %s: расхождение, макс %.3e (%s)' % (имя, макс, арг), file=sys.stderr)
    return наше


ОХВАТ = {}           # сколько вызовов каждого ядра прошло ядром, а сколько отвергнуто


def охват(**что):
    """Счётчик покрытия: `охват(просвет=1)` / `охват(просвет_отказ=1)`. ПРОВЕРКА сверяет только
    те вызовы, что прошли ядром, — по этому счётчику видно, что стадия правда перенесена."""
    for имя, дна in что.items():
        ОХВАТ[имя] = ОХВАТ.get(имя, 0) + дна


def отчёт(тихо=False):
    if ЦИКЛ:
        отчёт_цикла()                                 # сколько мазков сделал Rust, а почему — Python
    if ОХВАТ and not тихо:
        print('\nпокрытие ядер:')
        for имя, н in sorted(ОХВАТ.items()):
            print('   %-24s %7d' % (имя, н))
    if not _счёт:
        return {}
    if not тихо:
        print('\nнативные ядра — сверка с оригиналом:')
        for имя, (всего, плохо) in sorted(_счёт.items()):
            print('   %-12s вызовов %7d · несовпало %d %s' % (
                имя, всего, плохо, '✓' if плохо == 0 else '✗'))
    return {и: (т, п) for и, (т, п) in _счёт.items()}

# --------------------------------------------------------------- ядра
def _коробка(a, r, родная):
    тип = a.dtype
    if тип not in (np.float32, np.float64) or a.ndim != 2:
        return родная(a, r)
    a = np.ascontiguousarray(a)
    h, w = a.shape
    if Ф32:
        тип_сч = np.float32
    else:
        тип_сч = тип
    ответ = np.empty((h, w), тип_сч)
    в = a if a.dtype == тип_сч else np.ascontiguousarray(a, тип_сч)
    с = _буфер(int(б.scratch_len(h, w, r)), тип_сч)
    getattr(б, 'box_one_' + _суффикс(тип_сч))(_у(в), _у(ответ), _у(с), h, w, r)
    if ответ.dtype != тип:
        ответ = ответ.astype(тип)
    return ответ


def _коробка_цвет(a, r, родная):
    тип = a.dtype
    if тип not in (np.float32, np.float64) or a.ndim != 3:
        return родная(a, r)
    a = np.ascontiguousarray(a)
    c, h, w = a.shape
    тип_сч = np.float32 if Ф32 else тип
    ответ = np.empty((c, h, w), тип_сч)
    в = a if a.dtype == тип_сч else np.ascontiguousarray(a, тип_сч)
    с = _буфер(int(б.scratch_len(h, w, r)), тип_сч)
    getattr(б, 'box_channels_' + _суффикс(тип_сч))(_у(в), _у(ответ), _у(с), c, h, w, r)
    if ответ.dtype != тип:
        ответ = ответ.astype(тип)
    return ответ


def _брызги_разом(xs, ys, bw, bh, веса, сдвиги, родная):
    """Только f64: движок приносит сюда float64 всегда (проверено `probe_splat.py`)."""
    if SPLAT_RUN:
        наш = _брызги_окном(xs, ys, bw, bh, веса)
        if наш is not None:
            return наш
    if (xs.dtype != np.float64 or ys.dtype != np.float64 or xs.ndim != 1
            or any(w.dtype != np.float64 for w in веса) or len(веса) < 2):
        return родная(xs, ys, bw, bh, веса, сдвиги)
    n, k = len(xs), len(веса)
    xs = np.ascontiguousarray(xs)
    ys = np.ascontiguousarray(ys)
    wn = np.ascontiguousarray(np.stack(веса, axis=1))          # (n, k), C-порядок
    out = np.empty((k, bh, bw), np.float64)
    с = _буфер(int(б.splat_scratch_len(bw, bh, k)), np.float64)
    б.splat9_f64(_у(xs), _у(ys), n, bw, bh, _у(wn), k, _у(out), _у(с))
    return [np.ascontiguousarray(out[i]) for i in range(k)]


def _брызги_окном(xs, ys, bw, bh, веса):
    """П10: `_брызги_разом` окном по рамке следа (`stroke_splat_run_f64`, kistbox stroke_run.rs).

    Побитово == `splat9_f64` (сверено на 3648 полях реальных вызовов и полных листах,
    `out/_p10_stroke_run/П10_аналитика_stroke_run.md`): годность по полной сетке, тот порядок
    сложений, вне окна поля — нули (предобнулённый `out`, нули memset'а == нули склейки).
    Снимает ~половину dense-сетки шага (замер: 9.8→5.7 ГБ на лист 1400) и `np.stack` весов.
    None — не годно (любой повод: dtype/разрывность/k>16/страж ядра/сбой), зовётся старый путь."""
    try:
        n, k = len(xs), len(веса)
        НАТ_ПУЛ = _пул()
        НАТ_ПУЛ.pop('сплот-окно', None)               # П13: любой ранний выход/фолбэк = окна нет
        if (k < 2 or k > 16 or bw < 2 or xs.dtype != np.float64 or ys.dtype != np.float64
                or xs.ndim != 1 or len(ys) != n):
            return None
        xs = np.ascontiguousarray(xs)
        ys = np.ascontiguousarray(ys)
        if n == 0:
            out = np.zeros((k, bh, bw), np.float64)
            return [out[i] for i in range(k)]
        вк = []
        for i, w in enumerate(веса):
            if w.dtype != np.float64:
                return None
            if not w.flags.c_contiguous:
                w = np.ascontiguousarray(w)     # копия: движок приносит contiguous, это редкий путь
            вк.append(w)
        с = _буфер(int(б.stroke_splat_scratch(bw, bh, k)), np.float64, 'сплот-скреч')
        уу = _буфер(32, np.uintp, 'сплот-указатели')
        рм = _буфер(4, np.int64, 'сплот-рамка')
        for i, w in enumerate(вк):
            уу[i] = w.ctypes.data
        out = np.zeros((k, bh, bw), np.float64)
        н = б.stroke_splat_run_f64(_у(xs), _у(ys), n, bw, bh, _у(уу), k, _у(out), _у(с), _у(рм))
        if н == (1 << 64) - 1:                   # страж ядра: k > 16 — старый путь
            return None
        globals()['СПЛОТ_ОКНО'] = рм[:4].copy()  # рамка окна — этапу 3 (`stroke_tail` вложение)
        НАТ_ПУЛ['сплот-окно'] = (int(рм[0]), int(рм[1]), int(рм[2]), int(рм[3]))   # П13: ните-локально, снимается одним `tail_window.окно()`
        return [out[i] for i in range(k)]
    except Exception:                            # любой сбой ядра — рендер не роняем
        return None


def _размыть(a, раз, родная):
    if a.dtype != np.float64 or a.ndim != 2:
        return родная(a, раз)
    a = np.ascontiguousarray(a)
    h, w = a.shape
    out = np.empty((h, w), np.float64)
    b = _буфер(h * w, np.float64, 'размыть-b')
    c = _буфер(h * w, np.float64, 'размыть-c')
    б.blur121_f64(_у(a), _у(out), _у(b), _у(c), h, w, int(раз))
    return out


def _кс_в(rgb, родная, п):
    """`краска.в_кс`: линейный RGB (…, 3) → пигментное состояние (…, 2·полос).

    Матричное произведение с БАЗИС делает numpy: BLAS суммирует не в явном порядке, и явный цикл
    в Rust разошёлся бы в последний бит (`probe_matmul.py`). Всё остальное — в `ks_in_f64`.
    """
    а = np.asarray(rgb, dtype=np.float64)
    if а.ndim == 0 or а.shape[-1] != 3 or а.size == 0:
        return родная(rgb)
    а = np.ascontiguousarray(а)
    клип = _буфер(а.size, np.float64, 'кс-clip')[:а.size]
    б.clip_f64(_у(а), _у(клип), а.size, 0.0, 1.0)
    dot = клип.reshape(а.shape) @ п['базис'].T                 # (n, полос)
    out = np.empty(а.shape[:-1] + (2 * п['полос'],), np.float64)
    б.ks_in_f64(_у(dot), dot.size // п['полос'], п['полос'], п['пол'], п['потолок'],
                п['рассеяние'], _у(out))
    return out


def _кс_из(кс, родная, п):
    """`краска.из_кс`: пигментное состояние (…, 2·полос) → линейный RGB (…, 3)."""
    а = np.asarray(кс, dtype=np.float64)
    if а.ndim == 0 or а.shape[-1] != 2 * п['полос'] or а.size == 0:
        return родная(кс)
    а = np.ascontiguousarray(а)
    х = np.empty(а.shape[:-1] + (п['полос'],), np.float64)
    б.ks_mid_f64(_у(а), х.size // п['полос'], п['полос'], п['пол'], п['потолок'], _у(х))
    ответ = х @ п['обратно'].T                                 # (n, 3), тем же BLAS, что и в оригинале
    out = np.empty(а.shape[:-1] + (3,), np.float64)
    б.clip_f64(_у(ответ), _у(out), out.size, 0.0, 1.0)
    return out




# --------------------------------------------------------------- _ровнять (этап 2)
_СУММА_ФЛ = ctypes.CFUNCTYPE(ctypes.c_double, ctypes.c_void_p, ctypes.c_size_t)
_ЦВЕТ_ФЛ = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_void_p)


def _просум(а, n):
    """np.sum по сырому буферу (побитовый эталон numpy; своя pairwise расходится)."""
    if not n:
        return 0.0
    return float(np.sum(np.ctypeslib.as_array((ctypes.c_double * n).from_address(а))))


_СУММА_ГЛ = _СУММА_ФЛ(_просум)

_РОВ = None      # константы движка, заполняет `поставить`


def _цвет_cb(направление, п):
    """Колбэк цвета: направление 'в' — в_кс(rgb) → кс; 'из' — из_кс(кс) → rgb."""

    def считать(а, n, полос, out):
        if not n:
            return
        if направление == 'в':
            rgb = np.ctypeslib.as_array((ctypes.c_double * (n * 3)).from_address(а)).reshape(n, 3)
            кс = п['в_кс'](rgb)
            np.ctypeslib.as_array((ctypes.c_double * (n * 2 * полос)).from_address(out))[:] = кс.ravel()
        else:
            кс = np.ctypeslib.as_array((ctypes.c_double * (n * 2 * полос)).from_address(а)).reshape(n, 2 * полос)
            rgb = п['из_кс'](кс)
            np.ctypeslib.as_array((ctypes.c_double * (n * 3)).from_address(out))[:] = rgb.ravel()
    return _ЦВЕТ_ФЛ(считать)


ВКС_ГЛ, ИКС_ГЛ = None, None


def _ровнять(V, цвет, W, доля, тау, рядом, ц_рядом, трогает, след, краски, родная):
    """`_ровнять` ядром; фолбэк — оригинал (краски/сложные ветки, которые ядро не берёт)."""
    if краски is not None:
        return родная(V, цвет, W, доля, тау, рядом, ц_рядом, трогает, след, краски)
    if (V.dtype != np.float64 or V.ndim != 2 or цвет.dtype != np.float64
            or цвет.ndim != 3 or цвет.shape[:2] != V.shape):
        return родная(V, цвет, W, доля, тау, рядом, ц_рядом, трогает, след, краски)
    for а in (рядом, ц_рядом, трогает, след):
        if а is not None and а.dtype != np.float64:
            return родная(V, цвет, W, доля, тау, рядом, ц_рядом, трогает, след, краски)
    if (ПРИБЛ in ('f32', 'iir') and 'ровнять' not in ПРИБЛ_МИНУС
            and getattr(б, 'rovnyat_f32', None) is not None
            and _БАЗИС32 is not None):
        # П15: те же поля, но f32 (свёртка ×1,9), iir — плюс рекурсивная гауссиана вместо
        # FIR-коробок (ещё ~×2 на свёртках); поле движка остаётся f64 (касты на входе/выходе).
        р = _РОВ
        Vf = np.ascontiguousarray(V, np.float32)
        ц32 = np.ascontiguousarray(цвет, np.float32)
        h, w = Vf.shape
        v2 = np.empty((h, w), np.float32)
        ушло = np.empty((h, w), np.float32)
        ф32 = lambda а: None if а is None else np.ascontiguousarray(а, np.float32)  # noqa: E731
        ряд, цр, тр, сл = ф32(рядом), ф32(ц_рядом), ф32(трогает), ф32(след)
        у0 = lambda а: _у(а) if а is not None else None   # noqa: E731  # пустой указатель = слоя нет
        f = б.rovnyat_iir_f32 if ПРИБЛ == 'iir' else б.rovnyat_f32
        код = f(_у(Vf), _у(v2), _у(ц32), h, w, float(W), float(доля), float(тау),
                у0(ряд), у0(цр), у0(тр), у0(сл), _у(ушло),
                р['ровно'], р['ровно_щель'], р['мениск'][0], р['мениск'][1], р['мениск'][2],
                р['ровно_тон'], р['полос'], р['пол'], р['потолок'], р['рассеяние'],
                _у(_БАЗИС32), _у(_ОБРАТНО32))
        цвет[...] = ц32
        return (v2.astype(np.float64), ушло.astype(np.float64) if код else None)
    if _gpu is not None and _gpu.доступен():      # G2: один владелец контекста, f32 на 5090
        try:
            v2, ушло, ц2 = _gpu.ровнять(np.ascontiguousarray(V), np.ascontiguousarray(цвет),
                                        W, доля, тау, рядом, ц_рядом, трогает, след)
            цвет[...] = ц2
            return (v2, ушло)
        except Exception:
            pass                                   # любой сбой GPU — путь ядра/CPU ниже
    Vк = np.ascontiguousarray(V)
    цк = np.ascontiguousarray(цвет)
    h, w = Vк.shape
    v2 = np.empty((h, w), np.float64)
    ушло = np.empty((h, w), np.float64)
    р = _РОВ
    код = б.rovnyat_f64(
        _у(Vк), _у(v2), _у(цк), h, w, float(W), float(доля), float(тау),
        _у(рядом) if рядом is not None else None,
        _у(ц_рядом) if ц_рядом is not None else None,
        _у(трогает) if трогает is not None else None,
        _у(след) if след is not None else None,
        _у(ушло),
        р['ровно'], р['ровно_щель'], р['мениск'][0], р['мениск'][1], р['мениск'][2],
        р['ровно_тон'], р['полос'], р['пол'], р['потолок'], р['рассеяние'],
        _СУММА_ГЛ, ВКС_ГЛ, ИКС_ГЛ)
    if цк is not цвет:      # ядро пишет в `цк` на месте; когда `цвет` уже C-непрерывен, `цк` — ОН ЖЕ,
        цвет[...] = цк      # и копирование было бы копированием массива в себя (рамка × мазков памяти)
    return (v2, ушло if код else None)


# --------------------------------------------------------------- _шум (этап 5)
_М64 = (1 << 64) - 1


def _сост_из(б):
    """Состояние PCG64 (bit_generator) — 6 u64, какими его видит Rust."""
    с = б.state['state']
    ст, инк = int(с['state']), int(с['inc'])
    return np.array([(ст >> 64) & _М64, ст & _М64, (инк >> 64) & _М64, инк & _М64,
                     int(б.state.get('has_uint32', 0)), int(б.state.get('uinteger', 0))],
                    np.uint64)


def _сост_в(б, у):
    """Записать состояние PCG64 назад (продолжение потока с того же места)."""
    б.state = {
        'bit_generator': 'PCG64',
        'state': {'state': int(у[0]) << 64 | int(у[1]),
                  'inc': int(у[2]) << 64 | int(у[3])},
        'has_uint32': int(у[4]),
        'uinteger': int(у[5]),
    }


def _шум(rng, n, m, масштаб, родная):
    """`пряди._шум` ядром (`noise_f64`): тот же RNG, тот же порядок потребления."""
    if (not isinstance(rng, np.random.Generator) or type(rng.bit_generator) is not np.random.PCG64
            or not isinstance(n, (int, np.integer)) or not isinstance(m, (int, np.integer))
            or not isinstance(масштаб, (int, float, np.floating))):
        return родная(rng, n, m, масштаб)
    n, m = int(n), int(m)
    if n < 1 or m < 1:
        return родная(rng, n, m, масштаб)
    б_р = rng.bit_generator
    с = _сост_из(б_р)
    out = np.empty((n, m), np.float64)
    б.noise_f64(с.ctypes.data, out.ctypes.data, n, m, float(масштаб))
    _сост_в(б_р, с)
    return out


def _вмешать(V, вмешано, ц_нов, Cо, eps, родная):
    """`укладка._вмешать` ядром (`vmeshat_f64`): цвет — колбэками numpy тех же массивов."""
    if _РОВ is None or Cо is None:
        return родная(V, вмешано, ц_нов, Cо, eps)
    if (V.dtype != np.float64 or V.ndim != 2 or ц_нов.dtype != np.float64 or ц_нов.ndim != 3
            or Cо.dtype != np.float64 or Cо.ndim != 3
            or (вмешано is not None and (вмешано.dtype != np.float64
                                         or вмешано.shape != V.shape))):
        return родная(V, вмешано, ц_нов, Cо, eps)
    Vк = np.ascontiguousarray(V)
    цнк = np.ascontiguousarray(ц_нов)
    cок = np.ascontiguousarray(Cо)
    h, w = Vк.shape
    m = np.empty((h, w), np.float64)
    цв = np.empty((h, w, 3), np.float64)
    if _приближаем('вмешать') and getattr(б, 'vmeshat_f32', None) is not None \
            and _БАЗИС32 is not None:
        # П15: то же ядро в f32 (×1,79 на реальных вызовах); цвет — K/S в самом ядре
        # (f32-матрицы вместо колбэков numpy), поле движка остаётся f64.
        # ВАЖНО: все f32-касты — в локалы: `_у()` отдаёт голый указатель, и временный
        # массив умер бы до вызова ядра (указатель в освобождённую память).
        в32 = np.ascontiguousarray(Vк, np.float32)
        вн32 = np.ascontiguousarray(цнк, np.float32)
        сo32 = np.ascontiguousarray(cок, np.float32)
        вм32 = None if вмешано is None else np.ascontiguousarray(вмешано, np.float32)
        м32 = np.empty((h, w), np.float32)
        цв32 = np.empty((h, w, 3), np.float32)
        б.vmeshat_f32(_у(в32), _у(вм32) if вм32 is not None else None, _у(вн32), _у(сo32),
                      h, w, float(eps), _у(м32), _у(цв32), _РОВ['полос'],
                      _у(_БАЗИС32), _у(_ОБРАТНО32),
                      _РОВ['пол'], _РОВ['потолок'], _РОВ['рассеяние'])
        return м32.astype(np.float64), цв32.astype(np.float64)
    б.vmeshat_f64(_у(Vк), _у(вмешано) if вмешано is not None else None, _у(цнк), _у(cок),
                  h, w, float(eps), _у(m), _у(цв), _РОВ['полос'], ВКС_ГЛ, ИКС_ГЛ)
    return m, цв


def _сплошь(xs, ys, веса, X, Y, D, ii, jj, родная):
    """`укладка._сплошь` ядром (`spolsh_f64`): ответы длиннее входов.

    Копия входов допустима: срезы движка (`ii`, `jj`, `X` в видах) могут быть не C-непрерывны,
    а ядро читает их как C-порядок; ответы — свои буферы.
    """
    if _РОВ is None or ii.size == 0:
        return родная(xs, ys, веса, X, Y, D, ii, jj)
    if (xs.dtype != np.float64 or ys.dtype != np.float64
            or X.dtype != np.float64 or X.ndim != 2 or Y.dtype != np.float64
            or D.dtype != np.float64
            or ii.dtype not in (np.int64, np.intp) or jj.dtype not in (np.int64, np.intp)):
        return родная(xs, ys, веса, X, Y, D, ii, jj)
    ii = np.ascontiguousarray(ii, np.int64)
    jj = np.ascontiguousarray(jj, np.int64)
    X = np.ascontiguousarray(X)
    Y = np.ascontiguousarray(Y)
    D = np.ascontiguousarray(D)
    xs = np.ascontiguousarray(xs, np.float64)
    ys = np.ascontiguousarray(ys, np.float64)
    веса = [np.ascontiguousarray(w, np.float64) for w in веса]
    nx, n0 = xs.size, ii.size
    n_str, nm = X.shape[0], X.shape[1]
    if ii.min() < 0 or ii.max() >= n_str or jj.min() < 0 or jj.max() >= nm:
        return родная(xs, ys, веса, X, Y, D, ii, jj)

    # Ёмкость выходов: отсчёт делится на ceil(путь/шаг) частей, значит добавлений не больше
    # суммы (k−1). Считаем k той же математикой (n0 элементов, доли миллисекунды): буфер ровно
    # по нужде, ядро при несовпадении вернёт −1 и кусок досчитает Python.
    пред = np.maximum(ii - 1, 0)
    шёл = (ii > 0) & (D[пред, jj] > 0.0)
    dx = np.where(шёл, X[ii, jj] - X[пред, jj], 0.0)
    dy = np.where(шёл, Y[ii, jj] - Y[пред, jj], 0.0)
    гип = np.hypot(dx, dy)
    k = np.where(гип > _РОВ['сплошь0'], np.ceil(гип / _РОВ['сплошь1']), 1.0)
    нак = int((k - 1.0).sum())
    if нак <= 0:
        return родная(xs, ys, веса, X, Y, D, ii, jj)
    всего_наиб = nx + нак
    if _приближаем('сплошь') and getattr(б, 'spolsh_f32', None) is not None:
        # П15: тот же обход в f32 (×1,34); ответы приводятся обратно к f64 — вниз по
        # движку поплывут dtype, если отдать f32 как есть (NEP 50). Касты — в локалы:
        # указатель от временного массива повис бы над освобождённой памятью.
        x32 = np.ascontiguousarray(xs, np.float32)
        y32 = np.ascontiguousarray(ys, np.float32)
        х32 = np.ascontiguousarray(X, np.float32)
        у32 = np.ascontiguousarray(Y, np.float32)
        д32 = np.ascontiguousarray(D, np.float32)
        в32 = [np.ascontiguousarray(w, np.float32) for w in веса]
        вх32 = (ctypes.c_void_p * len(в32))(*[w.ctypes.data for w in в32])
        xo32 = np.zeros(всего_наиб, np.float32)
        yo32 = np.zeros(всего_наиб, np.float32)
        wo32 = [np.zeros(всего_наиб, np.float32) for _ in веса]
        вых32 = (ctypes.c_void_p * len(wo32))(*[w.ctypes.data for w in wo32])
        длина32 = ctypes.c_size_t(0)
        к32 = б.spolsh_f32(_у(x32), _у(y32), вх32, _у(xo32), _у(yo32), вых32, len(в32),
                           _у(х32), _у(у32), _у(д32), _у(ii), _у(jj),
                           n0, nx, n_str, nm,
                           float(_РОВ['сплошь0']), float(_РОВ['сплошь1']),
                           всего_наиб, ctypes.byref(длина32))
        стало32 = int(длина32.value)
        if к32 < 0:
            return родная(xs, ys, веса, X, Y, D, ii, jj)
        if к32 == 0:
            return xs, ys, веса
        return (xo32[:стало32].astype(np.float64), yo32[:стало32].astype(np.float64),
                [w[:стало32].astype(np.float64) for w in wo32])
    x_o = np.zeros(всего_наиб, np.float64)
    y_o = np.zeros(всего_наиб, np.float64)
    вх_w = (ctypes.c_void_p * len(веса))(*[w.ctypes.data for w in веса])
    w_o = [np.zeros(всего_наиб, np.float64) for _ in веса]
    вых_w = (ctypes.c_void_p * len(веса))(*[w.ctypes.data for w in w_o])
    out_len = ctypes.c_size_t(0)
    код = б.spolsh_f64(_у(xs), _у(ys), вх_w, _у(x_o), _у(y_o), вых_w, len(веса),
                       _у(X), _у(Y), _у(D), _у(ii), _у(jj),
                       n0, nx, n_str, nm,
                       float(_РОВ['сплошь0']), float(_РОВ['сплошь1']),
                       всего_наиб, ctypes.byref(out_len))
    стало = int(out_len.value)
    if код < 0:
        return родная(xs, ys, веса, X, Y, D, ii, jj)      # ядро хотело больше места — считает numpy
    if код == 0:
        # без изменений: движок возвращает вход как есть (те же массивы)
        return xs, ys, веса
    return (x_o[:стало], y_o[:стало], [w[:стало] for w in w_o])


def _тон_борозды(с, бор, профиль, масса, видно, недомес, ds, родная):
    """`борозда.тон_борозды` ядром (`ton_borozdy_f64`): все шаги поэлементны."""
    if _ТОНБОР is None or бор is None or getattr(с, 'вед', None) is None or недомес <= 0.0:
        return родная(с, бор, профиль, масса, видно, недомес, ds)
    if (профиль.dtype != np.float64 or масса.dtype != np.float64
            or видно.dtype != np.float64 or бор[0].dtype != np.float64):
        return родная(с, бор, профиль, масса, видно, недомес, ds)
    скр = np.ascontiguousarray(бор[0], np.float64)
    проф = np.ascontiguousarray(профиль, np.float64)
    мас = np.ascontiguousarray(масса, np.float64)
    вид = np.ascontiguousarray(видно, np.float64)
    ved = np.ascontiguousarray(с.вед, np.int64)
    n, nv = скр.shape
    nm = проф.shape[1]
    if n == 0 or nm == 0 or nv == 0:
        return родная(с, бор, профиль, масса, видно, недомес, ds)
    out = np.empty((n, nm, 3), np.float64)
    б.ton_borozdy_f64(_у(скр), _у(проф), _у(мас), _у(вид), _у(ved), n, nv, nm,
                      float(недомес), float(ds),
                      _ТОНБОР['тон0'], _ТОНБОР['тон1'], _ТОНБОР['тон2'], _ТОНБОР['тон3'],
                      _ТОНБОР['т4'].ctypes.data,
                      _ТОНБОР['веса0'], _ТОНБОР['веса1'], _ТОНБОР['веса2'], _у(out))
    return out


# --------------------------------------------------------------- в_плёнку (этап 3)
_ПЛ = None      # константы ядра, заполняет `поставить`


def _в_плёнку(self, d, ц, i0, i1, f0, f1, г, ii, jj, край, родная, из_кс, полос2):
    """`срастание.Струи.в_плёнку` ядром (`plenka_f64`): сбор и арифметика — попиксельно.

    Цвет ноши (`из_кс(self.кс)`) считает Python — тот самый `из_кс`, что подключён в движок
    (колбэк в numpy, побитово тот же вызов, что делает оригинал); `кладёт`/`доля` края тоже
    остаются в Python (чистые numpy-методы `Край`), ядро получает их ответы массивами.
    Фолбэк — оригинал на любой неподходящий вход или отказ ядра: он возвращает ровно то,
    что вернул бы оригинал (в т. ч. `self.обмен`).
    """
    л = getattr(self, 'L', None)
    вс = getattr(self, 'в_сыром', None)
    но = getattr(self, 'ношей', None)
    кс = getattr(self, 'кс', None)
    всё = (л, вс, но, кс, d, ц, i0, i1, f0, f1, г, ii, jj)
    отказ = lambda: родная(self, d, ц, i0, i1, f0, f1, г, ii, jj, край)  # noqa: E731
    if any(type(a) is not np.ndarray for a in всё):
        return отказ()
    if (л.dtype != np.float64 or л.ndim != 2
            or вс.dtype != np.float64 or вс.ndim != 2
            or но.dtype != np.float64 or но.ndim != 2 or но.shape != вс.shape
            or кс.dtype != np.float64 or кс.ndim != 3 or кс.shape[:2] != вс.shape
            or кс.shape[2] != полос2
            or d.dtype != np.float64 or d.ndim != 1
            or ц.dtype != np.float64 or ц.ndim != 2 or ц.shape != (d.size, 3)
            or any(a.dtype.kind not in 'iu' for a in (i0, i1, г, ii, jj))
            or i0.ndim != 1 or i1.ndim != 1 or i0.shape != i1.shape
            or ii.ndim != 1 or jj.ndim != 1 or ii.shape != d.shape or jj.shape != d.shape
            or г.ndim != 1 or i0.shape != (л.shape[0],) or г.shape != (л.shape[1],)):
        return отказ()
    f0к = np.ascontiguousarray(f0, np.float64)
    f1к = np.ascontiguousarray(f1, np.float64)
    if f0к.size != i0.size or f1к.size != i1.size:
        return отказ()
    if край is None:
        клада = дола = None
    else:
        try:
            клада = np.ascontiguousarray(край.кладёт(i0, i1, f0, f1, г, ii, jj), np.float64)
            дола = np.ascontiguousarray(край.доля(i0, i1, f0, f1, г, ii, jj), np.float64)
        except Exception:
            return отказ()
        if клада.shape != d.shape or дола.shape != d.shape:
            return отказ()
    try:
        ц_н = np.ascontiguousarray(из_кс(кс), np.float64)     # (Nc, nr, 3)
    except Exception:
        return отказ()
    if ц_н.shape != вс.shape + (3,):
        return отказ()
    i0к = np.ascontiguousarray(i0, np.int64)
    i1к = np.ascontiguousarray(i1, np.int64)
    гк = np.ascontiguousarray(г, np.int64)
    iiк = np.ascontiguousarray(ii, np.int64)
    jjк = np.ascontiguousarray(jj, np.int64)
    дк = np.ascontiguousarray(d)
    цк = np.ascontiguousarray(ц)
    ск = np.ascontiguousarray(вс)
    нк = np.ascontiguousarray(но)
    лк = np.ascontiguousarray(л)
    н0 = d.size
    d_о = np.empty(н0, np.float64)
    ц_о = np.empty((н0, 3), np.float64)
    обм = np.empty(н0, np.float64)
    кр_о = np.empty(н0, np.float64) if дола is not None else None
    код = б.plenka_f64(_у(дк), _у(цк), _у(лк), _у(ск), _у(нк), _у(ц_н),
                       _у(i0к), _у(i1к), _у(f0к.reshape(-1)), _у(f1к.reshape(-1)),
                       _у(гк), _у(iiк), _у(jjк),
                       _у(клада) if клада is not None else None,
                       _у(дола) if дола is not None else None,
                       н0, лк.shape[0], ск.shape[0], ск.shape[1], лк.shape[1],
                       _у(d_о), _у(ц_о), _у(обм),
                       _у(кр_о) if кр_о is not None else None)
    if код:
        return отказ()                          # индексы вне поля или ядро отказалось
    self.обмен = обм
    return (d_о, ц_о, край, [] if край is None else [кр_о])

# --------------------------------------------------------------- маски плёнки
_MASK_DT = np.uint8


def _как_u8(a):
    """bool/uint8-маска в C-непрерывный uint8 (побитово те же 0/1)."""
    if a.dtype == np.bool_:
        return np.ascontiguousarray(a.view(np.uint8))
    if a.dtype == np.uint8:
        return np.ascontiguousarray(a)
    return np.ascontiguousarray(a.astype(np.uint8))


def _рамка(a, поле, родная):
    if a.dtype != np.bool_ or a.ndim != 2:
        return родная(a, поле)
    a8 = _как_u8(a)
    буф = np.empty(4, np.int64)
    if not б.frame_u8(_у(a8), a.shape[0], a.shape[1], int(поле), _у(буф)):
        return родная(a, поле)              # ядро отказалось — рамку считает Python
    y0, y1, x0, x1 = (int(v) for v in буф)
    return (slice(max(y0, 0), min(y1, a.shape[0])),
            slice(max(x0, 0), min(x1, a.shape[1])))


def _круг(a, R, родная):
    if a.dtype != np.bool_ or a.ndim != 2:
        return родная(a, R)
    a8 = _как_u8(a)
    out = np.empty(a.shape, _MASK_DT)
    б.circle_u8(_у(a8), a.shape[0], a.shape[1], float(R), _у(out))
    return out.view(np.bool_)


def _мениск(плёнка, R, родная):
    if плёнка.dtype != np.bool_ or плёнка.ndim != 2:
        return родная(плёнка, R)
    п8 = _как_u8(плёнка)
    out = np.empty(плёнка.shape, _MASK_DT)
    б.meniscus_u8(_у(п8), плёнка.shape[0], плёнка.shape[1], float(R), _у(out))
    return out.view(np.bool_)


def _дыры(плёнка, R, родная):
    if плёнка.dtype != np.bool_ or плёнка.ndim != 2:
        return родная(плёнка, R)
    п8 = _как_u8(плёнка)
    out = np.empty(плёнка.shape, _MASK_DT)
    код = б.holes_u8(_у(п8), плёнка.shape[0], плёнка.shape[1], float(R), _у(out))
    if not код:
        return None
    return out.view(np.bool_)


def _разлить(зерно, где, проходов, родная):
    if (зерно.dtype != np.bool_ or где.dtype != np.bool_
            or зерно.shape != где.shape or зерно.ndim != 2):
        return родная(зерно, где, проходов)
    з8, г8 = _как_u8(зерно), _как_u8(где)
    out = np.empty(зерно.shape, _MASK_DT)
    б.flood_u8(_у(з8), _у(г8), зерно.shape[0], зерно.shape[1], int(проходов), _у(out))
    return out.view(np.bool_)


def _шов(своя, чужая, след_св, след_ч, W, родная):
    if (своя.dtype != np.bool_ or чужая.dtype != np.bool_
            or след_св.dtype != np.bool_ or след_ч.dtype != np.bool_
            or своя.shape != чужая.shape or след_св.shape != своя.shape
            or след_ч.shape != своя.shape):
        return родная(своя, чужая, след_св, след_ч, W)
    с8, ч8 = _как_u8(своя), _как_u8(чужая)
    сс8, сч8 = _как_u8(след_св), _как_u8(след_ч)
    out = np.empty(своя.shape, _MASK_DT)
    код = б.seam_u8(_у(с8), _у(ч8), _у(сс8), _у(сч8),
                    своя.shape[0], своя.shape[1], float(W), _у(out))
    if not код:
        return None
    return out.view(np.bool_)

# --------------------------------------------------------------- хвост мазка (этап 7)
def _валик_бока(D, с, к, p, расп, Вых, Hг, неровн, i0, i1, f0, f1, ds, W, густо, нет, родная):
    """`укладка._валик_бока` ядром (`tail_valik_f64`): гребень выдавленной краски по бокам следа.

    `D` меняется НА МЕСТЕ и тот же массив возвращается (копия потеряла бы запись). Редкие
    ветки ядро отвергает (возврат 1) и считает оригинал: замыкание кромки `_замкнуть`
    (`Ч._ВАЛИК[10] != 0`). Окна свёртки любой длины считает ядро: ≥ 16 — моделью CBLAS
    `ddot` (`dot_blas`, `BLAS_порядок.md` §2), побитово равной numpy. Валик случайных чисел
    не берёт, состояние кисти не трогает.
    """
    если = lambda: родная(D, с, к, p, расп, Вых, Hг, неровн, i0, i1, f0, f1, ds, W, густо, нет)
    вал = П.get('ВАЛ')
    if (вал is None or D.ndim != 2 or D.dtype != np.float64
            or not D.flags['C_CONTIGUOUS'] or not D.flags['WRITEABLE']
            or Вых.ndim != 2 or неровн.ndim != 2 or Hг.ndim != 1):
        return если()
    n, nm = D.shape
    nc, nr = Вых.shape
    if (неровн.shape != (nc, nr) or Hг.shape != (nr,)
            or f0.shape != (n, 1) or f1.shape != (n, 1)
            or i0.shape != (n,) or i1.shape != (n,)
            or с.nm != nm or с.nr != nr or n == 0 or nc == 0):
        return если()
    if (p.dtype != np.float64 or расп.dtype != np.float64 or Вых.dtype != np.float64
            or Hг.dtype != np.float64 or неровн.dtype != np.float64 or f0.dtype != np.float64
            or f1.dtype != np.float64 or i0.dtype not in (np.int64, np.intp)
            or i1.dtype not in (np.int64, np.intp)):
        return если()
    if i0.min() < 0 or i1.min() < 0 or i0.max() >= nc or i1.max() >= nc:
        return если()                                  # перенос шагов обязан адресовать шаги
    p, расп, Вых, Hг, неровн, i0, i1, f0, f1 = map(
        np.ascontiguousarray, (p, расп, Вых, Hг, неровн, i0, i1, f0, f1))
    код = б.tail_valik_f64(_у(D), n, nm, _у(p), _у(расп), _у(Вых), _у(неровн), _у(Hг), nc, nr,
                           _у(i0), _у(i1), _у(f0), _у(f1),
                           float(ds), float(W), float(густо),
                           1 if нет else 0,
                           1 if getattr(к, 'форма', '') == 'плоская' else 0,
                           float(getattr(к, 'остриё', 1.0)),
                           вал.ctypes.data, _у(вал[11:]))
    if код:
        return если()                                  # ядро ничего не меняло — считает numpy
    return D


def _зона_кома(ком, D, Xл, Yл, u, bh, bw, W, V, родная):
    """`укладка._зона_кома` ядром (`tail_zona_f64`): окно конца хода, зона кома и для каждого
    пикселя — номер пряди и путь вдоль неё. Входы только читаются, случайных чисел нет,
    состояние кисти не трогается. Ответ ядра 1 = None (краски нет / столба у конца нет /
    окно вырождено) — ровно как у оригинала; неподходящие входы отвергаются до вызова.
    """
    если = lambda: родная(ком, D, Xл, Yл, u, bh, bw, W, V)
    к = П.get('КОМ')
    if (к is None or D.ndim != 2 or ком.shape != D.shape or Xл.shape != D.shape
            or Yл.shape != D.shape or V.ndim != 2 or V.shape != (bh, bw)
            or u.ndim != 1 or D.shape[0] == 0 or u.shape[0] != D.shape[1]):
        return если()
    if any(a.dtype != np.float64 for a in (ком, D, Xл, Yл, u, V)):
        return если()
    ком, D, Xл, Yл, u, V = map(np.ascontiguousarray, (ком, D, Xл, Yл, u, V))
    n, nm = D.shape
    z = np.zeros(bh * bw, np.uint8)
    p = np.zeros(bh * bw, np.int64)
    q = np.zeros(bh * bw, np.float64)
    mt = np.zeros(4, np.int64)
    код = б.tail_zona_f64(_у(ком), _у(D), _у(Xл), _у(Yл), _у(u), n, nm,
                          _у(V), bh, bw, float(W), _у(к), _у(z), _у(p), _у(q), _у(mt))
    if код:
        return None
    h, w = int(mt[2]), int(mt[3])
    return (int(mt[0]), int(mt[1]),
            z[:h * w].reshape(h, w).view(np.bool_),
            p[:h * w].reshape(h, w), q[:h * w].reshape(h, w))


def _осел(V, цвет, W, зона, одна, родная):
    """`укладка._осел` ядром (`tail_osel_f64`): ком у конца хода оседает валом по прядям.
    Ответ — (плёнка, цвет): при оседании ядро пишет ПОЛНУЮ копию плёнки (и цвета) в новые
    массивы, как оригинал; возврат 1 — без изменений, отдаём те же массивы. Случайных
    чисел нет, состояние кисти не трогается, входы пишутся только в наши буферы.
    """
    если = lambda: родная(V, цвет, W, зона, одна)
    V0, цвет0 = V, цвет
    к = П.get('КОМ')
    if к is None or зона is None:
        return если()
    try:
        зy, зx, маска, P, Q = зона
    except (TypeError, ValueError):
        return если()
    hv, hw = V.shape
    if (V.ndim != 2 or V.dtype != np.float64
            or not isinstance(маска, np.ndarray) or маска.dtype != np.bool_ or маска.ndim != 2
            or not isinstance(P, np.ndarray) or P.dtype != np.intp
            or not isinstance(Q, np.ndarray) or Q.dtype != np.float64
            or P.shape != маска.shape or Q.shape != маска.shape):
        return если()
    h, w = маска.shape
    if зy < 0 or зx < 0 or зy + h > hv or зx + w > hw:
        return если()                                  # окно обязано лежать на холсте
    if цвет is not None and not одна and (цвет.ndim != 3 or цвет.shape != (hv, hw, 3)
                                          or цвет.dtype != np.float64):
        return если()
    V = np.ascontiguousarray(V)
    ц = None if (цвет is None or одна) else np.ascontiguousarray(цвет)
    м = np.ascontiguousarray(маска.view(np.uint8))
    P, Q = np.ascontiguousarray(P), np.ascontiguousarray(Q)
    v2 = np.empty_like(V)
    ц2 = np.empty_like(ц) if ц is not None else None
    код = б.tail_osel_f64(_у(V), hv, hw, None if ц is None else _у(ц),
                          int(зy), int(зx), h, w, _у(м), _у(P), _у(Q),
                          float(W), 1 if одна else 0, _у(к), _у(v2),
                          None if ц2 is None else _у(ц2))
    if код:
        return V0, цвет0
    return v2, (ц2 if ц is not None else цвет0)


def _сомкнуть(V_р, низ, сух, текуче, разбавитель, родная):
    """`укладка._сомкнуть` ядром (`tail_somknut_f64`): текучая плёнка хода затекает в низины
    сухой лежащей краски под ней. Рамку, наклон кромки (`_склон_кромки`, scipy EDT — он и
    остаётся Python) и финальную сборку/масштаб делает Python теми же numpy-выражениями,
    ядро портировало только цикл растекания — он и есть всё время функции. Случайных чисел
    нет, состояние кисти не трогается, входы не пишутся (ядро — в своей копии рамки).
    """
    если = lambda: родная(V_р, низ, сух, текуче, разбавитель)
    from кисть import укладка
    с = П.get('СМЫК')
    if (с is None or V_р.ndim != 2 or V_р.dtype != np.float64
            or низ.shape != V_р.shape or сух.shape != V_р.shape
            or низ.dtype != np.float64 or сух.dtype != np.float64
            or not isinstance(текуче, (int, float, np.floating, np.integer))):
        return если()
    V0, шагов, dt, степень, потолок = (float(x) for x in с)
    n = int(min(np.ceil(шагов * float(текуче) * укладка.Ч._ММ ** 2), потолок))
    есть = V_р > 0.0
    рамка = укладка._рамка(есть & (сух > 0.0), 2)
    if n <= 0 or рамка is None:
        return V_р                                             # считать нечего — как оригинал
    склон = укладка._склон_кромки(есть, разбавитель)
    V = np.array(V_р[рамка])                                     # копия: ядро пишет в неё
    b = np.ascontiguousarray(низ[рамка])
    м = np.ascontiguousarray(есть[рамка].view(np.uint8))
    е = None if склон is None else np.ascontiguousarray(np.maximum(склон[рамка], 0.05))
    hh, ww = V.shape
    б.tail_somknut_f64(_у(V), _у(b), _у(м), None if е is None else _у(е), hh, ww,
                       V0, dt, степень, n)
    итог = V_р.copy()
    итог[рамка] = V_р[рамка] + (np.maximum(V, 0.0) - V_р[рамка]) * укладка.зажать(
        сух[рамка], 0.0, 1.0)
    return итог * (V_р.sum() / max(float(итог.sum()), 1e-12))


# --------------------------------------------------------------- просвет (срастание, стадия A-1)
ПРИЧИНЫ = {}         # (стадия, причина) → сколько раз ядро отказалось


def _причина(имя, почему):
    """Записать, ПОЧЕМУ ядро отвергло вызов (покрытие смотрит `ОХВАТ`, причины — `ПРИЧИНЫ`)."""
    ПРИЧИНЫ[(имя, почему)] = ПРИЧИНЫ.get((имя, почему), 0) + 1
    охват(**{'отказ ' + имя: 1})


def _просвет_инит(self, rng, с, липн, уход, густо, N, ds, W, родная):
    """`срастание.Просвет.__init__` ядром (`prosvet_init_f64`): щели между прядями, перемычки
    через них и «края у открытой щели кладут тоньше» (срастание.py:39–70).

    PCG-поток (`rng` — свой на мазок, `укладка:2395`.spawn(1)) двигает ЯДРО теми же числами и
    в том же порядке, что numpy: сначала `_перемычки` (столбцы слева направо, внутри столбца —
    цикл по ходу, три `uniform` на виток), затем `_шум` (то же ядро `noise_f64`, что уже стоит
    вместо `пряди._шум`). Отказ (состав странной формы, не-PCG64, чужие типы/непрерывность) —
    numpy считает целиком; состояние потока при отказе не трогается, двойного расхода нет.
    """
    к = П.get('ПРОСВЕТ')
    если = lambda: родная(self, rng, с, липн, уход, густо, N, ds, W)
    if к is None:
        self.есть = False
        _причина('просвет_инит', 'нет констант')
        return если()
    щель0, щель1, мост0, мост1, раскрытие, порог, доля, внахлёст = (float(x) for x in к)
    ns, nr = int(с.ns), int(с.nr)
    nm = int(с.nm)
    self.доля, self.внахлёст = доля, внахлёст
    self.есть = ns >= 2 and float(густо) < 1.0 and (доля > 0.0 or раскрытие > 0.0)
    if not self.есть:
        охват(просвет_нет=1)
        return                                     # как оригинал: полей нет, RNG не тронут
    if (not isinstance(rng, np.random.Generator)
            or type(rng.bit_generator) is not np.random.PCG64):
        self.есть = False
        _причина('просвет_инит', 'не PCG64')
        return если()
    if not isinstance(N, (int, np.integer)):
        self.есть = False
        _причина('просвет_инит', 'N не целое')
        return если()
    N = int(N)
    по = (с.центр, с.полуш, с.ось_пряди, с.u, липн, уход)
    ц = (с.прядь, с.гребень)
    почему = None
    if N < 1 or ns < 2 or nr < 1 or nm < 1:
        почему = 'размеры'
    elif any(a.dtype != np.float64 for a in по):
        почему = 'тип поля'
    elif any(a.ndim != 2 for a in (липн, уход)):
        почему = 'липн/уход не матрица'
    elif липн.shape != (N, ns) or уход.shape != (N, ns):
        почему = 'липн %s уход %s при N=%d ns=%d' % (липн.shape, уход.shape, N, ns)
    elif (с.центр.shape != (nr,) or с.полуш.shape != (nr,) or с.ось_пряди.shape != (ns,)
          or с.u.shape != (nm,) or с.прядь.shape != (nr,) or с.гребень.shape != (nm,)):
        почему = 'состав: центр %s ось %s u %s прядь %s гребень %s при nr=%d ns=%d nm=%d' % (
            с.центр.shape, с.ось_пряди.shape, с.u.shape, с.прядь.shape, с.гребень.shape, nr, ns, nm)
    elif any(a.dtype not in (np.int64, np.intp) for a in ц):
        почему = 'тип целого'
    elif (int(с.гребень.min()) < 0 or int(с.гребень.max()) >= nr
          or int(с.прядь.min()) < 0 or int(с.прядь.max()) >= ns):
        почему = 'индекс за краем'
    if почему is not None:
        self.есть = False
        _причина('просвет_инит', почему)
        return если()
    центр, полуш, ось, u, липн, уход = map(np.ascontiguousarray, по)
    прядь, гребень = (np.ascontiguousarray(a, np.int64) for a in ц)
    поток = _сост_из(rng.bit_generator)
    лев, прав = np.empty(ns, np.float64), np.empty(ns, np.float64)
    кр_л, кр_п = np.empty(ns, np.int64), np.empty(ns, np.int64)
    отошёл = np.empty((N, 2), np.float64)
    ширина = np.empty((N, ns + 1), np.float64)
    затекла, открыта = np.empty((N, ns + 1), np.float64), np.empty((N, ns + 1), np.float64)
    тоньше = np.empty((N, nm), np.float64)
    кон = П['ПРОСВЕТ']
    код = б.prosvet_init_f64(поток.ctypes.data, _у(центр), _у(полуш), _у(прядь), _у(ось), _у(гребень),
                             _у(u), _у(липн), _у(уход), ns, nr, nm, N,
                             float(ds), float(W), float(густо), кон.ctypes.data,
                             _у(лев), _у(прав), _у(кр_л), _у(кр_п), _у(отошёл), _у(ширина),
                             _у(затекла), _у(открыта), _у(тоньше))
    if код:
        self.есть = False
        _причина('просвет_инит', 'ядро отвернуло (код %d)' % код)
        return если()                              # поток не двигали — numpy посчитает сам
    _сост_в(rng.bit_generator, поток)
    охват(просвет_инит=1)
    self.лев, self.прав, self.кр_л, self.кр_п = лев, прав, кр_л, кр_п
    self.отошёл, self.ширина = отошёл, ширина
    self.затекла, self.открыта, self.тоньше = затекла, открыта, тоньше


def _просвет_открыть(self, D, с, шир, тау_ds, задет, родная):
    """`срастание.Просвет.открыть` ядром (`prosvet_otkryt_f64`, срастание.py:72–105): у открытой
    щели крайние гребни кладут тоньше, у затёкшей — отдают краске плёнки свою долю.

    `D` только читается, ответ — новый массив (как у оригинала). `затекла`, `на_px`, `a`, `b` —
    те же новые массивы, что навешивает оригинал. `bincount`/`add.reduceat`/`add.at`/
    `searchsorted` — порядок сложения ядро повторяет (последовательно по сегменту и по
    столбцам a, затем b), поэтому совпадает побитово. Редкие формы (`гребень` не покрывает все
    пряди, `задет` уходит за край) ядро отвергает — их считает numpy.
    """
    если = lambda: родная(self, D, с, шир, тау_ds, задет)
    if not getattr(self, 'есть', False):
        return если()
    ns = int(len(self.лев))
    мм = ns + 1
    почему = None
    if D.ndim != 2 or D.dtype != np.float64 or not D.flags['C_CONTIGUOUS']:
        почему = 'D'
    else:
        n, nm = D.shape
        гр = с.гребень
        з = None if задет is None else np.ascontiguousarray(задет)
        поля = (self.тоньше, self.затекла, self.ширина)
        if n < 1 or nm < 1:
            почему = 'размер D'
        elif any(a.dtype != np.float64 for a in поля):
            почему = 'поля: ' + ', '.join('%s%s%s' % (a.dtype.str, a.shape,
                                                      'C' if a.flags['C_CONTIGUOUS'] else '?')
                                          for a in поля)
        elif self.тоньше.shape != (n, nm):
            почему = 'тоньше %s при D %s' % (self.тоньше.shape, D.shape)
        elif self.затекла.shape != (n, мм) or self.ширина.shape != (n, мм):
            почему = 'затекла/ширина %s при ns=%d' % (self.затекла.shape, ns)
        elif гр.dtype not in (np.int64, np.intp) or гр.shape != (nm,):
            почему = 'гребень'
        elif int(гр.min()) < 0 or int(гр.max()) >= с.nr:
            почему = 'гребень за краем'
        elif (self.кр_л.dtype not in (np.int64, np.intp) or self.кр_л.shape != (ns,)
              or self.кр_п.shape != (ns,)):
            почему = 'кр_л/кр_п'
        elif з is not None and (з.dtype != np.float64 or з.shape != (n, nm)):
            почему = 'задет %s' % (з.shape,)
    if почему is not None:
        _причина('просвет_открыть', почему)
        return если()
    гр = np.ascontiguousarray(гр, np.int64)
    кл, кп = np.ascontiguousarray(self.кр_л, np.int64), np.ascontiguousarray(self.кр_п, np.int64)
    # `затекла`/`ширина` — из `np.concatenate`, C-порядок; `тоньше` движок собирает fancy-индексом
    # и ufunc'ом с KEEPORDER — он бывает F-порядка, ядро читает его по шагам (копия дороже)
    зат, шир_массив = (np.ascontiguousarray(a) for a in поля[1:])
    ш = self.тоньше.strides
    if ш[1] == 8:
        тн_0, тн_1 = int(self.тоньше.shape[1]), 1
    elif ш[0] == 8:
        тн_0, тн_1 = 1, int(self.тоньше.shape[0])
    else:
        _причина('просвет_открыть', 'тоньше strides %s' % (ш,))
        return если()
    a = np.concatenate([кп[:-1], [кл[0], кп[-1]]])            # гребни по сторонам щели
    b = np.concatenate([кл[1:], [кл[0], кп[-1]]])
    ответ = np.empty((n, nm), np.float64)
    затекла, на_px = np.empty((n, мм), np.float64), np.empty((n, мм), np.float64)
    код = б.prosvet_otkryt_f64(_у(D), _у(ответ), _у(self.тоньше), тн_0, тн_1, _у(зат),
                               _у(шир_массив), None if з is None else _у(з),
                               _у(кл), _у(кп), _у(гр), n, nm, ns, int(с.nr),
                               float(шир), float(тау_ds), float(self.доля),
                               1 if self.оба else 0, _у(затекла), _у(на_px))
    if код:
        _причина('просвет_открыть', 'ядро отвернуло (код %d)' % код)
        return если()
    self.затекла, self.на_px, self.a, self.b = затекла, на_px, a, b
    охват(просвет_открыть=1, **({'просвет_открыть_задет': 1} if з is not None else {}))
    return ответ


def _поля_просвета(п):
    """Поля `Просвет`, которые сверяет ПРОВЕРКА (плюс флаг `есть` и константы)."""
    if not getattr(п, 'есть', False):
        return (np.array(0.0),)
    return (п.лев, п.прав, п.кр_л, п.кр_п, п.отошёл, п.ширина, п.затекла, п.открыта, п.тоньше,
            np.array(п.доля), np.array(п.внахлёст))


def _просвет_в_растр(self, xs, ys, веса, с, D, на_холст, отст, конч, цвета, i0, ax, ay,
                     расп, bx0, by0, расп0, вдоль, вкось, родная):
    """`срастание.Просвет.в_растр` ядром (`prosvet_v_rast_f64`, срастание.py:107–159): точки
    плёнки затёкших щелей дописываются за отсчётами следа.

    Замыкания в ядро не идут (решение стадии A-1b): `на_холст`/`вдоль` считают здесь `X`,`Y`
    (и `X0`,`Y0`, `врозь`) теми же вызовами, ядро делает остальной цикл. Чисел не тратит —
    при отказе родная считает заново без расхождения потока. Двухпроходная: счётчик точек,
    буферы ровно по нему, заполнение.
    """
    если = lambda: родная(self, xs, ys, веса, с, D, на_холст, отст, конч, цвета, i0, ax, ay,
                          расп, bx0, by0, расп0, вдоль, вкось)
    if not getattr(self, 'есть', False) or getattr(self, 'a', None) is None:
        return если()
    ns = int(с.ns)
    м, nr = ns - 1, int(с.nr)
    гр = np.concatenate([self.кр_п[:-1], self.кр_л[1:], [self.кр_л[0], self.кр_п[-1]]])
    уи = np.concatenate([self.прав[:-1], self.лев[1:], [self.лев[0], self.прав[-1]]])
    пр = np.concatenate([np.arange(max(м, 0)), np.arange(1, ns), [0, ns - 1]])
    ог, кг = отст[гр], конч[гр]
    X, Y = на_холст(уи, пр, ог, кг)
    врозь = None
    if вдоль is not None and м >= 1:
        вд = вдоль(ог, кг)
        врозь = (вд[:, м:2 * м] - вд[:, :м]) * вкось[:, None]
    X0 = Y0 = None
    if расп0 is not None:
        X0, Y0 = на_холст(уи, пр, ог, кг, было=True)
    нп, i064 = self.на_px, np.ascontiguousarray(i0, np.int64)
    a, b = (np.ascontiguousarray(q, np.int64) for q in (self.a, self.b))
    зр = None if врозь is None else np.ascontiguousarray(врозь)
    n = len(ax)
    why = None
    if not (_годен(X, (n, 2 * ns)) and _годен(Y, (n, 2 * ns)) and _годен(ax, (n,))
            and _годен(ay, (n,)) and _годен(нп, (n, ns + 1)) and _годен(self.отошёл, (n, 2))):
        why = 'форма хода/просвета'
    elif цвета.ndim != 3 or tuple(цвета.shape[1:]) != (nr, 3) or not _годен(цвета):
        why = 'цвета %s' % (цвета.shape,)
    elif (i064.ndim != 1 or len(i064) != n or (n and (int(i064.min()) < 0
          or int(i064.max()) >= цвета.shape[0]))):
        why = 'i0'
    elif a.shape != (ns + 1,) or b.shape != (ns + 1,) or int(a.max()) >= nr or int(b.max()) >= nr:
        why = 'a/b'
    elif not (xs.ndim == ys.ndim == 1 and xs.dtype == ys.dtype == np.float64
              and len(xs) == len(ys) and all(np.ndim(w) == 1 and len(w) == len(xs) for w in веса)):
        why = 'xs/ys/веса'
    elif зр is not None and not _годен(зр, (n, м)):
        why = 'врозь %s' % (зр.shape,)
    elif not (X0 is None or (Y0 is not None and _годен(X0, (n, 2 * ns)) and _годен(Y0, (n, 2 * ns)))):
        why = 'X0/Y0'
    elif not _годен(расп, (n,)) or not (расп0 is None or _годен(расп0, (n,))):
        why = 'расп/расп0'
    if why is not None:
        _причина('просвет_в_растр', why)
        return если()
    рас = (_у(X), _у(Y), None if X0 is None else _у(X0), None if Y0 is None else _у(Y0),
           _у(ax), _у(ay), _у(нп), _у(self.отошёл), _у(a), _у(b), _у(цвета), _у(i064))
    скал = (n, ns, nr, _у(np.ascontiguousarray(расп)), 0 if расп0 is None else 1,
            None if расп0 is None else _у(np.ascontiguousarray(расп0)),
            None if зр is None else _у(зр),
            float(self.внахлёст), float(bx0), float(by0))
    к = б.prosvet_v_rast_f64(None, None, None, None, 0, *рас, 0, *скал)
    if к < 0:
        _причина('просвет_в_растр', 'счётчик отвергнут')
        return если()
    if к == 0:                                       # плёнки нет — оригинал тоже ничего не дописал
        охват(просвет_в_растр=1, просвет_в_растр_пусто=1)
        return xs, ys, веса
    xa, ya, da = (np.empty(int(к), np.float64) for _ in range(3))
    wa = np.empty((int(к), 3), np.float64)
    к2 = б.prosvet_v_rast_f64(_у(xa), _у(ya), _у(da), _у(wa), int(к), *рас, 1, *скал)
    if к2 != к:
        _причина('просвет_в_растр', 'расхождение счёта %d≠%d' % (к2, к))
        return если()
    свои = [da, wa[:, 0], wa[:, 1], wa[:, 2]]
    охват(просвет_в_растр=1)
    return (np.concatenate([xs, xa]), np.concatenate([ys, ya]),
            [np.concatenate([w, свои[i] if i < 4 else np.zeros(int(к), np.float64)])
             for i, w in enumerate(веса)])


def _вал_в_растр(self, xs, ys, веса, с, W, на_холст, отст, i0, bx0, by0, родная, ср):
    """`срастание.Вал.в_растр` ядром (`val_v_rast_f64`, срастание.py:476–500): откос поднятой
    сырой краски по обе кромки следа.

    `u`/`за`/`вес` заводятся здесь той же группировкой (сумма `вес` — `np.sum`, pairwise);
    замыкание `на_холст` и декодирование `кс` (`из_кс` уже нативен) — тоже здесь, ядро делает
    сборку точек и `nonzero`.
    """
    если = lambda: родная(self, xs, ys, веса, с, W, на_холст, отст, i0, bx0, by0)
    if not self.объём.any():
        return если()
    Ч = ср.Ч
    шир = float(Ч._СРАСТ_ВАЛ[1]) + float(Ч._СРАСТ_ВАЛ[2]) * float(W)
    внутрь = min(7.0, 0.5 * float(с.полуширина))
    нп = max(int(np.ceil((шир + внутрь) / 0.5)), 2)
    шаг = (шир + внутрь) / нп
    за = [-внутрь + ((j + 0.5) * шаг) for j in range(нп)]
    вес = np.array([1.0 - z / шир if z > 0.0 else 1.0 + z / внутрь for z in за], np.float64)
    вес = вес / вес.sum()                            # pairwise-сумма numpy — та же функция
    кромка = float(с.полуширина) - float(Ч._ЯДРО)
    u = np.array([-кромка - z for z in за] + [кромка + z for z in за], np.float64)
    край = np.array([0] * нп + [int(с.nr) - 1] * нп)
    X, Y = на_холст(u, с.прядь[край], отст[край], np.zeros(2 * нп))
    i064 = np.ascontiguousarray(i0, np.int64)
    кс = ср.из_кс(self.кс)
    why = None
    if not (_годен(X, (len(i064), 2 * нп)) and _годен(Y, (len(i064), 2 * нп))
            and _годен(вес, (нп,)) and _годен(u, (2 * нп,))):
        why = 'у/Х/Y/вес'
    elif not _годен(self.объём) or self.объём.ndim != 2 or self.объём.shape[1] != 2:
        why = 'объём'
    elif not _годен(кс, (self.объём.shape[0], 2, 3)):
        why = 'кс %s' % (кс.shape,)
    elif (i064.ndim != 1 or (len(i064) and (int(i064.min()) < 0
          or int(i064.max()) >= self.объём.shape[0]))):
        why = 'i0'
    elif not (xs.ndim == ys.ndim == 1 and xs.dtype == ys.dtype == np.float64
              and len(xs) == len(ys) and all(np.ndim(w) == 1 and len(w) == len(xs) for w in веса)):
        why = 'xs/ys/веса'
    if why is not None:
        _причина('вал_в_растр', why)
        return если()
    верх = int(нп * np.count_nonzero(self.объём[i064] > 0.0))   # d>0 ⇒ объём>0 (вес всегда >0)
    if верх == 0:
        охват(вал_в_растр=1, вал_в_растр_пусто=1)
        return xs, ys, веса
    xa, ya, da = (np.empty(верх, np.float64) for _ in range(3))
    wa = np.empty((верх, 3), np.float64)
    к = б.val_v_rast_f64(_у(xa), _у(ya), _у(da), _у(wa), верх,
                         _у(X), _у(Y), _у(self.объём), _у(кс), _у(i064), _у(вес),
                         len(i064), нп, float(bx0), float(by0))
    if к < 0:
        _причина('вал_в_растр', 'ядро отвернуло')
        return если()
    if к == 0:
        охват(вал_в_растр=1, вал_в_растр_пусто=1)
        return xs, ys, веса
    xa, ya, da, wa = xa[:к], ya[:к], da[:к], wa[:к]
    свои = [da, wa[:, 0], wa[:, 1], wa[:, 2]]
    охват(вал_в_растр=1)
    return (np.concatenate([xs, xa]), np.concatenate([ys, ya]),
            [np.concatenate([w, свои[i] if i < 4 else np.zeros(к, np.float64)])
             for i, w in enumerate(веса)])


# --------------------------------------------------------------- A-2: `укладка._разровнять`
def _разровнять(hо, wо, схо, Cо, Aо, wо_подв, трогает, мастихин, чистая, по_волосу, родная):
    """`укладка._разровнять` ядром (`razrownyat_f64`, укладка.py:2083–2098, мягкая.ровно 345,
    укладка._несёт_сырость 654): разравнивание сырого рельефа под кистью — коробки r=8, перенос
    влажности/схвата/цвета прибывшей краской. Суммы — модель numpy (`сумма_кадра`, чанки 8192 +
    pairwise; цвет — последовательный обход, пробы `probe_sum2d_c/d.py`). Чисел не тратит —
    при отказе родная считает заново без расхождения потока. Поля — кусок мазка (bh, bw)."""
    если = lambda: родная(hо, wо, схо, Cо, Aо, wо_подв, трогает, мастихин, чистая, по_волосу)
    from кисть import укладка
    if Cо is None or not isinstance(hо, np.ndarray) or hо.ndim != 2:
        return если()
    h, w = hо.shape
    if isinstance(по_волосу, np.ndarray):
        вол, вол_ск = по_волосу, 0.0
    else:
        вол, вол_ск = None, float(по_волосу)
    why = None
    for имя, a in (('hо', hо), ('wо', wо), ('схо', схо), ('Aо', Aо),
                   ('wо_подв', wо_подв), ('трогает', трогает)):
        if not _годен(a, (h, w)):
            why = имя
            break
    if why is None and not _годен(Cо, (h, w, 3)):
        why = 'Cо %s' % (Cо.shape,)
    if why is None and вол is not None and not _годен(вол, (h, w)):
        why = 'по_волосу'
    if why is not None:
        _причина('разровнять', why)
        return если()
    от_h, от_w, от_сх = (np.empty((h, w), np.float64) for _ in range(3))
    от_с = np.empty((h, w, 3), np.float64)
    if _приближаем('разровнять') and getattr(б, 'razrownyat_f32', None) is not None:
        # П15: те же коробки r=8 в f32 (×1,57). Пороговое сравнение цвета на изолинии
        # может флипнуть (0.016 % пикселей по замерам) — приёмка глазами. Касты — в
        # локалы: указатель от временного массива повис бы над освобождённой памятью.
        ск32 = _буфер(int(б.razrownyat_scratch_f32(h, w)))
        h32 = np.ascontiguousarray(hо, np.float32)
        w32 = np.ascontiguousarray(wо, np.float32)
        сh32 = np.ascontiguousarray(схо, np.float32)
        a32 = np.ascontiguousarray(Aо, np.float32)
        п32 = np.ascontiguousarray(wо_подв, np.float32)
        т32 = np.ascontiguousarray(трогает, np.float32)
        c32 = np.ascontiguousarray(Cо, np.float32)
        в32 = None if вол is None else np.ascontiguousarray(вол, np.float32)
        оh, оw, оs = (np.empty((h, w), np.float32) for _ in range(3))
        оc = np.empty((h, w, 3), np.float32)
        к32 = б.razrownyat_f32(h, w, _у(h32), _у(w32), _у(сh32), _у(a32), _у(п32), _у(т32),
                               _у(c32), _у(в32) if в32 is not None else None,
                               вол_ск, int(bool(мастихин)), int(bool(чистая)),
                               float(укладка.Ч._РОВНЯЕТ[0]), float(укладка.Ч._РОВНЯЕТ[1]),
                               float(укладка.Ч._БЕЗ_ЦВЕТА),
                               _у(оh), _у(оw), _у(оs), _у(оc), _у(ск32))
        if к32 == 0:
            охват(разровнять=1)
            return оh.astype(np.float64), оw.astype(np.float64), оs.astype(np.float64), \
                оc.astype(np.float64)
    ск = _буфер(int(б.razrownyat_scratch(h, w)))
    к = б.razrownyat_f64(h, w, _у(hо), _у(wо), _у(схо), _у(Aо), _у(wо_подв), _у(трогает),
                         _у(Cо), _у(вол) if вол is not None else None, вол_ск,
                         int(bool(мастихин)), int(bool(чистая)),
                         float(укладка.Ч._РОВНЯЕТ[0]), float(укладка.Ч._РОВНЯЕТ[1]),
                         float(укладка.Ч._БЕЗ_ЦВЕТА),
                         _у(от_h), _у(от_w), _у(от_сх), _у(от_с), _у(ск))
    if к != 0:
        _причина('разровнять', 'ядро отвернуло %d' % к)
        return если()
    охват(разровнять=1)
    return от_h, от_w, от_сх, от_с


def _цвет_по_гребням_py(цвета, i0, i1, г, ii, jj, f0, f1, тон_бор):
    """Оригинал строк 2761–2763 тела `положить_мазок`: имена берутся из `кисть.укладка`,
    там же, где их видит копия тела (`fast.по_гребню` — тот же объект)."""
    from кисть import укладка
    ц = укладка.по_гребню(цвета, i0, г, ii, jj) * f0[ii] + укладка.по_гребню(цвета, i1, г, ii, jj) * f1[ii]
    if тон_бор is not None:
        ц = укладка.зажать(ц * укладка.по_отсчётам(тон_бор, ii, jj), 0.0, 1.0)
    return ц


def _цвет_по_гребням(цвета, i0, i1, г, ii, jj, f0, f1, тон_бор, родная):
    """`положить_мазок` 2761–2763 ядром (`cvet_po_grebnyam_f64`, стадия A-3a): цвет по гребням —
    линейная интерполяция двух шагов переноса на гребнях отсчётов следа, тон борозд и зажим.
    Поэлементный gather и `a*f0 + b*f1` над f64, сумм нет — побитово. Чисел не тратит."""
    if not (_годен(цвета) and цвета.ndim == 3 and цвета.shape[2] == 3):
        _причина('цвет по гребням', 'цвета %s' % (getattr(цвета, 'shape', None),))
        return родная(цвета, i0, i1, г, ii, jj, f0, f1, тон_бор)
    цел = lambda a: (isinstance(a, np.ndarray) and a.dtype == np.intp and a.flags['C_CONTIGUOUS'])
    # ii/jj из `np.nonzero` трёхмерной маски — трёхмерное view с шаг 3; значения те же,
    # собираем в непрерывные (копия только индексов, чисел не тратит)
    if ii.dtype == np.intp and jj.dtype == np.intp:
        ii, jj = np.ascontiguousarray(ii), np.ascontiguousarray(jj)
    if not all(map(цел, (i0, i1, ii, jj))):
        _причина('цвет по гребням', 'индексы')
        return родная(цвета, i0, i1, г, ii, jj, f0, f1, тон_бор)
    if not (цел(г) and г.ndim == 1):
        _причина('цвет по гребням', 'гребень %s' % (getattr(г, 'dtype', None),))
        return родная(цвета, i0, i1, г, ii, jj, f0, f1, тон_бор)
    if not (_годен(f0) and _годен(f1) and f0.ndim in (1, 2) and f1.ndim in (1, 2)):
        _причина('цвет по гребням', 'f0/f1')
        return родная(цвета, i0, i1, г, ii, jj, f0, f1, тон_бор)
    ф0, ф1 = f0.reshape(-1), f1.reshape(-1)
    нм = int(г.shape[0])
    if тон_бор is not None and not _годен(тон_бор, (тон_бор.shape[0], нм, 3)):
        _причина('цвет по гребням', 'тон_бор %s' % (тон_бор.shape,))
        return родная(цвета, i0, i1, г, ii, jj, f0, f1, тон_бор)
    нc, nr, _ = int(цвета.shape[0]), int(цвета.shape[1]), 3
    к = int(ii.shape[0])
    от = np.empty((к, 3), np.float64)
    р = б.cvet_po_grebnyam_f64(_у(цвета), _у(i0), _у(i1), _у(г), _у(ii), _у(jj), _у(ф0), _у(ф1),
                               _у(тон_бор) if тон_бор is not None else None,
                               int(i0.shape[0]), нc, nr, нм, к, _у(от))
    if р != 0:
        _причина('цвет по гребням', 'ядро отвернуло %d' % р)
        return родная(цвета, i0, i1, г, ii, jj, f0, f1, тон_бор)
    охват(цвет_по_гребням=1)
    return от


# --------------------------------------------------------------- ноша (срастание)
def _годен(a, форма=None):
    """массив годен как есть: float64, непрерывный, нужной формы. Копию делать нельзя —
    оригинал считает по этим байтам, любое преобразование типа меняет результат."""
    return (isinstance(a, np.ndarray) and a.dtype == np.float64 and a.flags['C_CONTIGUOUS']
            and (форма is None or a.shape == форма))


def _сойти(вал, c, уходит, кс_капли, струи, сыро, родная, п):
    """`срастание.Вал.сойти` — ноша (подобранная сырая краска) сходит с кончика первой:
    на гребень или, у тонкой краски по сырому, в струи под волосками.

    Всё поэлементно по гребням, сумм нет — порядок сложения не влияет, совпадение побитовое.
    Состояние ноши (`объём`, `за_шаг`, `стёрто`) ядро меняет на месте, как оригинал.
    """
    н = вал.ноша
    if н is None:
        return родная(вал, c, уходит, кс_капли, струи, сыро)
    nr, полос2 = int(н.объём.shape[0]), int(н.кс.shape[1])
    if not (_годен(уходит, (nr,)) and _годен(кс_капли, (nr, полос2)) and _годен(н.объём, (nr,))
            and _годен(н.за_шаг, (nr,)) and _годен(н.кс, (nr, полос2))):
        return родная(вал, c, уходит, кс_капли, струи, сыро)
    стёрто = getattr(н, 'стёрто', None)
    if стёрто is None:
        стёрто = н.стёрто = np.zeros(nr, np.float64)
    if струи is None:                                    # `Вал.сойти` без струй: шаг `в_струи` не делается
        доля_к = ношей = в_сыром = кс_струи = None
        равно, сы = 1.0, уходит
    else:
        if not (_годен(струи.доля_к) and _годен(струи.ношей) and _годен(струи.в_сыром)
                and _годен(струи.кс) and _годен(сыро, (nr,))):
            return родная(вал, c, уходит, кс_капли, струи, сыро)
        доля_к, ношей, в_сыром, кс_струи = (струи.доля_к[c], струи.ношей[c],
                                            струи.в_сыром[c], струи.кс[c])
        равно, сы = float(струи.равно), сыро
    out_кс, out_у = np.empty((nr, полос2), np.float64), np.empty(nr, np.float64)
    б.nosha_soyti_f64(_у(уходит), _у(кс_капли), _у(сы), _у(н.объём), _у(н.за_шаг), _у(н.кс), _у(стёрто),
                     None if доля_к is None else _у(доля_к), None if ношей is None else _у(ношей),
                     None if в_сыром is None else _у(в_сыром), None if кс_струи is None else _у(кс_струи),
                     равно, п['тянет3'], _у(out_кс), _у(out_у), nr, полос2)
    return out_кс, out_у


def _в_каплю(н, капля, кс_капли, родная):
    """`срастание.Ноша.в_каплю` — несошедшая ноша вмешана в каплю кончика."""
    nr, полос2 = н.объём.shape, н.кс.shape[1]
    if not (_годен(капля, (nr,)) and _годен(кс_капли, (nr, полос2)) and _годен(н.объём, (nr,))
            and _годен(н.кс, (nr, полос2)) and _годен(getattr(н, 'стёрто', None), (nr,))):
        return родная(н, капля, кс_капли)
    out_капля, out_кс = np.empty(nr, np.float64), np.empty((nr, полос2), np.float64)
    б.nosha_v_kaplyu_f64(_у(капля), _у(кс_капли), _у(н.объём), _у(н.стёрто), _у(н.кс),
                       _у(out_капля), _у(out_кс), nr, полос2)
    return out_капля, out_кс


def _перелив(вал, c, новая, полная, чужая, кс_холста, родная, место=None):
    """`срастание.Вал.перелив` + `Ноша.взять` одним вызовом: что не влезло на кончик — валом за
    кромку, остальное подобранное — ношей (или в каплю / вверх по ворсу).

    Каплю и подобранное оригинал возвращает НОВЫМИ массивами, поэтому менять их на месте можно:
    в `положить_мазок` оба приходят из сложения (`капля + своя + чужая`), других ссылок на них нет.
    """
    н = вал.ноша
    if н is None:
        return родная(вал, c, новая, полная, чужая, кс_холста, место)
    nr, полос2 = int(н.объём.shape[0]), int(н.кс.shape[1])
    годно = (_годен(новая, (nr,)) and _годен(полная, (nr,)) and _годен(чужая, (nr,))
             and _годен(кс_холста, (nr, полос2)) and _годен(н.объём, (nr,))
             and _годен(н.кс, (nr, полос2)) and _годен(н.за_шаг, (nr,)) and _годен(н.вверх, (nr,))
             and _годен(н.вверх_кс, (nr, полос2)) and вал.лево.dtype == np.bool_
             and _годен(вал.ширина, (nr,))
             and вал.объём[c].flags['C_CONTIGUOUS'] and вал.кс[c].flags['C_CONTIGUOUS'])
    if not годно or (место is not None and not _годен(место, (nr,))):
        return родная(вал, c, новая, полная, чужая, кс_холста, место)
    б.val_pereliv_f64(_у(новая), _у(полная), _у(чужая), _у(кс_холста),
                      None if место is None else _у(место),
                      _у(н.объём), _у(н.кс), _у(н.за_шаг), _у(н.вверх), _у(н.вверх_кс),
                      _у(вал.лево), _у(вал.объём[c]), _у(вал.кс[c]),
                      float(н.шагов), П['тянет0'], float(вал.держит), float(вал.в_каплю),
                      _у(вал.ширина), nr, полос2)
    return новая, чужая


# ────────────────────────────────── цикл контактов мазка: ОДИН вызов на мазок
#
# Накладные расходы numpy на мазок (~1500 вызовов по 30–60 чисел) съедают ~20 с листа, и перенос
# по одному методу их не убирает: они переезжают в ctypes. Здесь их нет: за мазок — один переход.
# Ядро (`kistbox::contact`) повторяет транскрипцию `chain_step.шаг_контакта`, сверенную с движком
# побитово на 99 реальных мазках. Переносится живой путь: ожил редкий инструмент (`скупо`, `рвёт`,
# `жк`, `жилка`, `цепляет`, `стыки`, `обмен`, `мяг`, …) — возвращаем None, шаг делает Python.

_РЕДКИЕ = ('скупо', 'рвёт', 'загрузка', 'тонко', 'жилка', 'цепляет', 'цепляет_кр', 'стыки',
           'обмен', 'мяг', 'жк', 'край_рвёт')


class _Цикл(ctypes.Structure):
    """порядок и типы полей — как `kistbox::contact::Step` (меняются только вместе)"""
    _fields_ = [
        ('nc', ctypes.c_size_t), ('nr', ctypes.c_size_t), ('nband', ctypes.c_size_t),
        ('w', ctypes.c_double), ('ht', ctypes.c_void_p), ('mt', ctypes.c_double),
        ('step', ctypes.c_double), ('gusto', ctypes.c_double), ('alive', ctypes.c_double),
        ('krut', ctypes.c_double), ('bryushkom', ctypes.c_double), ('polnee', ctypes.c_double),
        ('chistaya', ctypes.c_ubyte), ('odna', ctypes.c_ubyte),
        ('ks_svoya_ryadami', ctypes.c_ubyte),
        ('uz5', ctypes.c_double), ('uz10', ctypes.c_double), ('uz11', ctypes.c_double),
        ('uz12', ctypes.c_double), ('uz13', ctypes.c_double), ('uz14', ctypes.c_double),
        ('podushka0', ctypes.c_double), ('podushka_hod', ctypes.c_double),
        ('porog_vt', ctypes.c_double), ('podushka_k', ctypes.c_double),
        ('hod_vt', ctypes.c_double), ('myagk_vt', ctypes.c_double),
        ('ostrovaya0', ctypes.c_double), ('tyanet0', ctypes.c_double),
        ('tyanet3', ctypes.c_double), ('derzhit', ctypes.c_double),
        ('val_v_kaplyu', ctypes.c_double), ('shagov', ctypes.c_double),
        ('ravno', ctypes.c_double),
        ('kas_k', ctypes.c_void_p), ('otdacha', ctypes.c_void_p), ('rashod', ctypes.c_void_p),
        ('syr_g', ctypes.c_void_p), ('nazhim_vt', ctypes.c_void_p), ('nerovn', ctypes.c_void_p),
        ('dobavka0', ctypes.c_void_p), ('rellef', ctypes.c_void_p), ('gustota', ctypes.c_void_p),
        ('sloy', ctypes.c_void_p), ('otp', ctypes.c_void_p), ('sryv', ctypes.c_void_p),
        ('uhodit', ctypes.c_void_p), ('ks_holsta', ctypes.c_void_p), ('legkaya', ctypes.c_void_p),
        ('v_syrom', ctypes.c_void_p), ('kray_beret', ctypes.c_void_p),
        ('ks_svoya', ctypes.c_void_p), ('ks_krasok', ctypes.c_void_p),
        ('nomera', ctypes.c_void_p), ('gr', ctypes.c_void_p), ('u_kraya_vt', ctypes.c_void_p),
        ('polnaya', ctypes.c_void_p),
        ('kaplya', ctypes.c_void_p), ('ks_kapli', ctypes.c_void_p),
        ('zaryad', ctypes.c_void_p), ('zaryad0', ctypes.c_void_p),
        ('zapas_px', ctypes.c_void_p), ('po_syromu', ctypes.c_void_p),
        ('po_holstu', ctypes.c_void_p),
        ('n_obem', ctypes.c_void_p), ('n_ks', ctypes.c_void_p), ('n_za_shag', ctypes.c_void_p),
        ('n_sterto', ctypes.c_void_p), ('n_vverh', ctypes.c_void_p),
        ('n_vverh_ks', ctypes.c_void_p),
        ('v_levo', ctypes.c_void_p), ('v_shirina', ctypes.c_void_p),
        ('v_obem', ctypes.c_void_p), ('v_ks', ctypes.c_void_p),
        ('s_dolya_k', ctypes.c_void_p), ('s_noshey', ctypes.c_void_p),
        ('s_v_syrom', ctypes.c_void_p), ('s_ks', ctypes.c_void_p),
        ('vuhod', ctypes.c_void_p), ('syt', ctypes.c_void_p), ('sgus', ctypes.c_void_p),
        ('vtir', ctypes.c_void_p), ('beret', ctypes.c_void_p), ('cv', ctypes.c_void_p),
        ('kaplya_o', ctypes.c_void_p), ('ks_kapli_o', ctypes.c_void_p),
        ('zaryad_o', ctypes.c_void_p), ('po_syromu_o', ctypes.c_void_p),
        ('po_holstu_o', ctypes.c_void_p), ('mesto_o', ctypes.c_void_p),
        ('stop', ctypes.c_size_t),
    ]


б.contact_step_f64.restype = ctypes.c_int
б.contact_step_f64.argtypes = [ctypes.c_void_p]
ЦИКЛ = os.environ.get('KIST_ЦИКЛ', '1') != '0'
СТОП = int(os.environ.get('KIST_СТОП', '0'))     # сделать только первые N контактов (probe_stop.py)
_К = None


def _константы_цикла():
    """числа закона берёт движок, а не Rust: таблица физики мазка живёт в `кисть/`"""
    global _К
    if _К is None:
        from кисть import укладка, срастание
        ч = укладка.Ч
        _К = dict(
            uz5=float(ч._КАПЛЯ_УЗК[5]), uz10=float(ч._КАПЛЯ_УЗК[10]),
            uz11=float(ч._КАПЛЯ_УЗК[11]), uz12=float(ч._КАПЛЯ_УЗК[12]),
            uz13=float(ч._КАПЛЯ_УЗК[13]), uz14=float(ч._КАПЛЯ_УЗК[14]),
            podushka0=float(укладка._ПОДУШКА_0), podushka_hod=float(укладка._ПОДУШКА_ХОД),
            porog_vt=float(укладка._ПОРОГ_ВТИР), podushka_k=float(укладка._ПОДУШКА),
            hod_vt=float(укладка._ХОД_ВТИР), myagk_vt=float(укладка._МЯГК_ВТИР),
            ostrovaya0=float(ч._ОСТРАЯ[0]),
            tyanet0=float(срастание.Ч._СРАСТ_ТЯНЕТ[0]),
            tyanet3=float(срастание.Ч._СРАСТ_ТЯНЕТ[3]))
    return _К


СЧЁТ = {'мазков': 0, 'ядро': 0, 'отказ': {}}


def _отказ(причина):
    """почему шаг делает Python — по этому счёту видно, что мешает вынести в ядро ещё"""
    СЧЁТ['отказ'][причина] = СЧЁТ['отказ'].get(причина, 0) + 1
    return None


def отчёт_цикла():
    """сколько мазков сделал Rust и почему остальные достались Python (ищет, что мешает)"""
    всего = СЧЁТ['ядро'] + sum(СЧЁТ['отказ'].values())
    print('  цикл контактов: %d мазков · через ядро %d · откатов %d'
          % (всего, СЧЁТ['ядро'], sum(СЧЁТ['отказ'].values())))
    for имя, число in sorted(СЧЁТ['отказ'].items(), key=lambda kv: -kv[1]):
        print('    %-14s %d' % (имя, число))


def шаг_контакта(L):
    """Весь цикл контактов (`укладка:2551…2642`) одним вызовом. `L` — локали кадра
    `положить_мазок`. Ответ — что присвоить после цикла (None — шаг делает Python).

    `Вых`, `Сыт`, `Цв`, `Сгус`, `Втир`, `берёт` ядро пишет в массивы движка на месте, поэтому
    возвращаются только те имена, которые движок в цикле ПЕРЕВЯЗЫВАЕТ.
    """
    if not ЦИКЛ:
        return None
    for имя in _РЕДКИЕ:
        if имя in L and L[имя] is not None:
            return _отказ('редкий:' + имя)
    к = _константы_цикла()
    nc, nr = int(L['Nc']), int(L['nr'])
    н = L['вал'].ноша if L.get('вал') is not None else None
    вал, струи = L.get('вал'), L.get('струи')
    край = L.get('край')
    полос2 = np.shape(L['кс_капли'])[1]
    берёт = L.get('берёт')
    втир = L.get('Втир')
    лёгкая = L.get('лёгкая')
    # Входы ядра — float64 нужной формы. НЕПРЕРЫВНОСТЬ здесь не обязательна: `добавка0` в движке
    # это `np.broadcast_to` (представление с шагом 0), а копия совпадает побитово, потому что это
    # перекладывание байтов, а не арифметика. Непрерывными обязаны быть только те массивы, куда
    # ядро ПИШЕТ (`Вых`, `Сыт`, `Цв`, `Сгус`, `Втир`, `берёт`, состояние ноши) — копия там
    # потеряла бы запись.
    пер = {'кас_к': (nc, nr), 'неровн': (nc, nr), 'добавка0': (nc, nr), 'рельеф': (nc, nr),
           'густота': (nc, nr), 'уходит': (nc, nr), 'отдача': (nc,), 'расход': (nc,),
           'отп': (nc,), 'срыв': (nc,), 'слой_от_нажима': (nc,), 'полная': (nr,),
           'капля': (nr,), 'заряд': (nr,), 'заряд0': (nr,), 'запас_px': (nr,),
           'по_сырому': (nr,), 'по_холсту': (nr,), 'кс_капли': (nr, полос2), 'Hг': (nr,)}
    if L.get('живая', 0.0) > 0:
        пер['лёгкая'] = (nc,)
    if берёт is not None:
        пер.update({'сыр_г': (nc, nr), 'нажим_вт': (nc,), 'у_края_вт': (nr,),
                    'кс_холста': (nc, nr, полос2)})
    входы = {}
    for имя, форма in пер.items():
        а = L.get(имя)
        if not isinstance(а, np.ndarray) or а.dtype != np.float64 or а.shape != форма:
            return _отказ('форма:' + имя)
        входы[имя] = а if а.flags['C_CONTIGUOUS'] else np.ascontiguousarray(а)
    for имя, форма in (('Вых', (nc, nr)), ('Сыт', (nc, nr)), ('Цв', (nc, nr, полос2)),
                       ('Сгус', (nc, nr))):
        if not _годен(L.get(имя), форма):             # ядро пишет в них на месте: без копии
            return _отказ('буфер:' + имя)
    if берёт is not None and not (_годен(L.get('Втир'), (nc, nr))
                                  and _годен(L.get('берёт'), (nc, nr))):
        return _отказ('буфер:Втир/берёт')
    if не_годны(L, вал, струи, н, край, nc, nr, полос2):
        return _отказ('состояние')
    for имя, тип in (('номера', np.int64), ('гр', np.int64)):
        а = L.get(имя)
        if not isinstance(а, np.ndarray) or а.dtype != тип:
            return _отказ(имя)
        входы[имя] = а if а.flags['C_CONTIGUOUS'] else np.ascontiguousarray(а)
    for имя in ('кс_своя', 'кс_красок', 'в_сыром'):
        а = L.get(имя)
        if а is None and имя == 'в_сыром':
            continue                                 # струй нет — ядру и не надо
        if имя == 'кс_красок' and L['одна']:
            continue                                 # одна краска: рядов красок нет, ядро не смотрит
        if not isinstance(а, np.ndarray) or а.dtype != np.float64:
            return _отказ(имя)
        входы[имя] = а if а.flags['C_CONTIGUOUS'] else np.ascontiguousarray(а)
    if край is not None:
        а = getattr(край, 'берёт', None)
        if not isinstance(а, np.ndarray) or а.dtype != np.float64:
            return _отказ('край.берёт')
        входы['край_берёт'] = а if а.flags['C_CONTIGUOUS'] else np.ascontiguousarray(а)

    с = _Цикл()
    с.nc, с.nr, с.nband = nc, nr, полос2
    for имя in ('W', 'мт', 'шаг_к', 'густо', 'живая', 'круть', 'полнее', 'брюшком'):
        if isinstance(L.get(имя), np.ndarray):
            return _отказ('скаляр:' + имя)           # ядро ждёт скаляр, а движок дал поле
    с.w, с.mt, с.step = float(L['W']), float(L['мт']), float(L['шаг_к'])
    с.gusto, с.alive, с.krut = float(L['густо']), float(L['живая']), float(L['круть'])
    с.bryushkom = float(L['брюшком'] if L.get('брюшком') is not None else 0.0)
    с.polnee = float(L['полнее'] if L.get('полнее') is not None else 1.0)
    с.chistaya = 1 if L['чистая'] else 0
    с.odna = 1 if L['одна'] else 0
    с.ks_svoya_ryadami = 1 if L.get('узкий_набор') else 0
    for имя, значение in к.items():
        setattr(с, имя, значение)
    с.derzhit = float(вал.держит) if вал is not None else 0.0
    с.val_v_kaplyu = float(вал.в_каплю) if вал is not None else 0.0
    с.shagov = float(н.шагов) if н is not None else 1.0
    с.ravno = float(струи.равно) if струи is not None else 1.0
    с.stop = СТОП
    ряд = lambda имя: _у(входы[имя]) if имя in входы else None        # noqa: E731
    с.ht = ряд('Hг')
    с.kas_k, с.otdacha, с.rashod = ряд('кас_к'), ряд('отдача'), ряд('расход')
    с.syr_g, с.nazhim_vt = ряд('сыр_г'), ряд('нажим_вт')
    с.nerovn, с.dobavka0, с.rellef, с.gustota = (ряд('неровн'), ряд('добавка0'),
                                                 ряд('рельеф'), ряд('густота'))
    с.sloy, с.otp, с.sryv, с.uhodit = (ряд('слой_от_нажима'), ряд('отп'), ряд('срыв'),
                                       ряд('уходит'))
    с.ks_holsta, с.legkaya = ряд('кс_холста'), ряд('лёгкая')
    с.v_syrom, с.kray_beret = ряд('в_сыром'), ряд('край_берёт')
    с.ks_svoya, с.ks_krasok = ряд('кс_своя'), ряд('кс_красок')
    с.nomera, с.gr, с.u_kraya_vt, с.polnaya = (ряд('номера'), ряд('гр'), ряд('у_края_вт'),
                                               ряд('полная'))
    с.kaplya, с.ks_kapli, с.zaryad, с.zaryad0 = (ряд('капля'), ряд('кс_капли'), ряд('заряд'),
                                                 ряд('заряд0'))
    с.zapas_px, с.po_syromu, с.po_holstu = (ряд('запас_px'), ряд('по_сырому'), ряд('по_холсту'))
    if н is not None:
        if getattr(н, 'стёрто', None) is None:
            н.стёрто = np.zeros(nr, np.float64)          # движок заводит его же нулями
        (с.n_obem, с.n_ks, с.n_za_shag, с.n_sterto, с.n_vverh,
         с.n_vverh_ks) = (_у(н.объём), _у(н.кс), _у(н.за_шаг), _у(н.стёрто), _у(н.вверх),
                          _у(н.вверх_кс))
    if вал is not None:
        (с.v_levo, с.v_shirina, с.v_obem, с.v_ks) = (_у(вал.лево), _у(вал.ширина),
                                                     _у(вал.объём), _у(вал.кс))
    if струи is not None:
        (с.s_dolya_k, с.s_noshey, с.s_v_syrom, с.s_ks) = (_у(струи.доля_к), _у(струи.ношей),
                                                          _у(струи.в_сыром), _у(струи.кс))
    выход = [np.empty(nr, np.float64) for _ in range(4)]
    (с.vuhod, с.syt, с.sgus, с.vtir, с.beret, с.cv) = (
        _у(L['Вых']), _у(L['Сыт']), _у(L['Сгус']),
        _у(L['Втир']) if L.get('Втир') is not None else None,
        _у(L['берёт']) if L.get('берёт') is not None else None, _у(L['Цв']))
    (с.kaplya_o, с.zaryad_o, с.po_syromu_o, с.po_holstu_o) = (_у(выход[0]), _у(выход[1]),
                                                              _у(выход[2]), _у(выход[3]))
    с.ks_kapli_o = _у(кс_капли_o := np.empty((nr, полос2), np.float64))
    с.mesto_o = _у(место_o := np.zeros(nr, np.float64))
    if б.contact_step_f64(ctypes.byref(с)) != 0:
        return _отказ('ядро')
    if струи is not None:
        струи.место = место_o
    СЧЁТ['ядро'] += 1
    return {'капля': выход[0], 'кс_капли': кс_капли_o, 'заряд': выход[1],
            'по_сырому': выход[2], 'по_холсту': выход[3]}


def не_годны(L, вал, струи, н, край, nc, nr, полос2):
    """состояние `Вал`/`Ноша`/`Струи` — то, что ядро меняет на месте: тоже побитовогодно"""
    if (струи is not None or вал is not None) and н is None:
        return True                                  # `Вал.перелив`/`сойти` без ноши считают иначе
    if L.get('узкий_набор') and nr > 1:
        return True                                  # `_делят_каплю` в ядре не перенесён
    if н is not None:
        for поле, форма in (('объём', (nr,)), ('кс', (nr, полос2)), ('за_шаг', (nr,)),
                            ('вверх', (nr,)), ('вверх_кс', (nr, полос2))):
            if not _годен(getattr(н, поле, None), форма):
                return True
    if вал is not None:
        if not (isinstance(вал.лево, np.ndarray) and вал.лево.dtype == np.bool_
                and вал.лево.flags['C_CONTIGUOUS'] and вал.лево.shape == (nr,)):
            return True
        if not (_годен(вал.ширина, (nr,)) and _годен(вал.объём, (nc, 2))
                and _годен(вал.кс, (nc, 2, полос2))):
            return True
    if струи is not None:
        for поле, форма in (('доля_к', (nc, nr)), ('ношей', (nc, nr)), ('в_сыром', (nc, nr)),
                            ('кс', (nc, nr, полос2))):
            if not _годен(getattr(струи, поле, None), форма):
                return True
    if край is not None and not _годен(getattr(край, 'берёт', None), (nc, nr)):
        return True
    return False


# --------------------------------------------------------------- установка
_родные = {}
ВКЛЮЧЕНО = False


def поставить(только=None):
    """Подменить функции движка нативными. `только` — какие именно (по именам ниже).

    Повторный полный вызов ничего не делает: подмена навешивается НА ТЕКУЩУЮ функцию модуля,
    поэтому второй вызов обернул бы уже обёрнутую (`_коробка` вызвала бы ядро дважды). `только`
    с фильтром — отдельный случай: там список ядер свой, он применяется явно.
    """
    global ВКЛЮЧЕНО
    if ВКЛЮЧЕНО and только is None:
        return
    ВКЛЮЧЕНО = True
    from кисть import укладка

    выбрать = (lambda им: им in только) if только is not None else (lambda им: True)

    if выбрать('коробка'):
        _родные['_коробка'] = укладка._коробка
        _рк = _родные['_коробка']

        def коробка(a, r, _родная=_рк):
            наш = _коробка(a, r, _родная)
            if ПРОВЕРКА:
                _сверка('_коробка', наш, _родная(a, r), 'r=%d' % r)
            return наш
        укладка._коробка = коробка

    if выбрать('цвет'):
        _родные['_коробка_цвет'] = укладка._коробка_цвет
        _рц = _родные['_коробка_цвет']

        def коробка_цвет(a, r, _родная=_рц):
            наш = _коробка_цвет(a, r, _родная)
            if ПРОВЕРКА:
                _сверка('_коробка_цвет', наш, _родная(a, r), 'r=%d' % r)
            return наш
        укладка._коробка_цвет = коробка_цвет

    if выбрать('брызги'):
        _родные['_брызги_разом'] = укладка._брызги_разом
        _рб = _родные['_брызги_разом']

        def брызги_разом(xs, ys, bw, bh, веса, сдвиги, _родная=_рб):
            наш = _брызги_разом(xs, ys, bw, bh, веса, сдвиги, _родная)
            if ПРОВЕРКА:
                _сверка('_брызги_разом', наш, _родная(xs, ys, bw, bh, веса, сдвиги),
                        'n=%d bw=%d bh=%d k=%d' % (len(xs), bw, bh, len(веса)))
            return наш
        укладка._брызги_разом = брызги_разом

        if SPLAT_RUN:
            # П13 (этап 3): хвост мазка внутри рамки окна сплота — `tail_window.py`,
            # стадии подсценариев в копии тела `stroke_body.py` (`МАЗОК_ХВОСТ`).
            # Только под `KIST_SPLAT_RUN`: при снятом флаге имя не появляется и тело
            # идёт оригинальными строками (золотые листы не двигаются).
            import tail_window
            tail_window.привязать(укладка, sys.modules[__name__])
            укладка.МАЗОК_ХВОСТ = tail_window
            print('  хвост мазка окном сплота (стадия П13) подхвачен')

    if выбрать('размыть'):
        _родные['_размыть'] = укладка._размыть
        _рр = _родные['_размыть']

        def размыть(a, раз=1, _родная=_рр):
            наш = _размыть(a, раз, _родная)
            if ПРОВЕРКА:
                _сверка('_размыть', наш, _родная(a, раз), 'раз=%d' % раз)
            return наш
        укладка._размыть = размыть

    if выбрать('кс'):
        # `в_кс`/`из_кс` импортированы в пять модулей через `from .краска import …`, то есть
        # связаны по имени в каждом из них. Правим всем, где это всё ещё оригинал.
        from кисть import краска
        п = {'базис': np.ascontiguousarray(краска.БАЗИС),
             'обратно': np.ascontiguousarray(краска.ОБРАТНО),
             'полос': int(краска.ПОЛОС), 'пол': float(краска._ПОЛ),
             'потолок': float(краска._ПОТОЛОК), 'рассеяние': float(краска._РАССЕЯНИЕ0)}
        оригиналы = {'в_кс': краска.в_кс, 'из_кс': краска.из_кс}
        считают = {'в_кс': _кс_в, 'из_кс': _кс_из}
        новые = {}
        for им, родная in оригиналы.items():
            _родные[им] = родная

            def сделать(x, _родная=родная, _считать=считают[им], _им=им):
                наш = _считать(x, _родная, п)
                if ПРОВЕРКА:
                    _сверка(_им, наш, _родная(x), 'форма %s' % (np.shape(x),))
                return наш
            новые[им] = сделать
        тронутые = []
        for имя_мод, мод in list(sys.modules.items()):
            if not имя_мод.startswith('кисть'):
                continue
            for им, новая in новые.items():
                if getattr(мод, им, None) is оригиналы[им]:
                    setattr(мод, им, новая)
                    тронутые.append('%s.%s' % (имя_мод.split('.')[-1], им))
        print('  в_кс/из_кс подменены в: %s' % ', '.join(sorted(set(тронутые))))

    if выбрать('маски'):
        # `_рамка`/`_круг`/`_разлить`/`_мениск`/`_дыры`/`_шов` — фундамент `_ровнять` (этап 2 плана).
        # Сверено побитово на 863 настоящих вызовах (`dump_masks.py` + `verify_masks.py`).
        маски = [('_рамка', _рамка), ('_круг', _круг), ('_разлить', _разлить),
                 ('_мениск', _мениск), ('_дыры', _дыры), ('_шов', _шов)]
        новые = {}
        for имя, считать in маски:
            родная = getattr(укладка, имя)
            _родные[имя] = родная

            def сделать(*арг, _родная=родная, _считать=считать, _им=имя):
                наш = _считать(*арг, _родная)
                if ПРОВЕРКА:
                    _сверка(_им, наш, _родная(*арг), '')
                return наш
            новые[имя] = сделать
            setattr(укладка, имя, сделать)
        print('  маски плёнки подменены: %s' % ', '.join(sorted(новые)))

    if выбрать('ровнять'):
        # `_ровнять` целиком ядром (этап 2). Сверено побитово на 40 настоящих вызовах (`verify_rovnyat.py`).
        модуль = globals()
        from кисть import краска as _кра
        модуль['_РОВ'] = {
            'ровно': float(укладка.Ч._РОВНО), 'ровно_щель': float(укладка.Ч._РОВНО_ЩЕЛЬ),
            'мениск': tuple(float(v) for v in укладка.Ч._МЕНИСК),
            'ровно_тон': float(укладка.Ч._РОВНО_ТОН), 'полос': int(_кра.ПОЛОС),
            'сплошь0': float(укладка.Ч._СПЛОШЬ[0]),
            'сплошь1': float(укладка.Ч._СПЛОШЬ[1]),
            'пол': float(_кра._ПОЛ), 'потолок': float(_кра._ПОТОЛОК),
            'рассеяние': float(_кра._РАССЕЯНИЕ0), 'в_кс': _кра.в_кс, 'из_кс': _кра.из_кс,
        }
        модуль['ВКС_ГЛ'] = _цвет_cb('в', модуль['_РОВ'])
        модуль['ИКС_ГЛ'] = _цвет_cb('из', модуль['_РОВ'])
        модуль['_БАЗИС32'] = np.ascontiguousarray(_кра.БАЗИС, np.float32)     # (полос, 3) — П15-ядра
        модуль['_ОБРАТНО32'] = np.ascontiguousarray(_кра.ОБРАТНО, np.float32)  # (3, полос)
        _родные['_ровнять'] = укладка._ровнять
        _рр = укладка._ровнять

        def ровнять(V, цвет, W, доля, тау, рядом=None, ц_рядом=None, трогает=None, след=None,
                    краски=None, _родная=_рр):
            наш = _ровнять(V, цвет, W, доля, тау, рядом, ц_рядом, трогает, след, краски, _родная)
            return наш
        укладка._ровнять = ровнять
        print('  _ровнять (этап 2) подменена')

    if выбрать('шум'):
        # `пряди._шум` ядром (этап 5): один RNG, тот же порядок потребления. Сверено побитово на
        # 600 настоящих вызовах (`verify_noise.py`).
        from кисть import пряди as _пр
        родная = _пр._шум
        _родные['_шум'] = родная

        def сделать(rng, n, m, масштаб, _родная=родная):
            return _шум(rng, n, m, масштаб, _родная)

        тронутые = [имя_мод for имя_мод, мод in list(sys.modules.items())
                    if имя_мод.startswith('кисть') and getattr(мод, '_шум', None) is родная]
        for имя_мод in тронутые:
            setattr(sys.modules[имя_мод], '_шум', сделать)
        _пр._шум = сделать
        print('  _шум (этап 5) подменена в: %s' % ', '.join(sorted(
            m.split('.')[-1] for m in тронутые)))

    if выбрать('вмешать'):
        # `_вмешать` ядром (этап 4): цвет — колбэками numpy. Сверено побитово на 125 настоящих
        # вызовах (`verify_vmeshat.py`).
        _родные['_вмешать'] = укладка._вмешать
        _рв = укладка._вмешать

        def вмешать(V, вмешано, ц_нов, Cо, eps, _родная=_рв):
            return _вмешать(V, вмешано, ц_нов, Cо, eps, _родная)
        укладка._вмешать = вмешать
        print('  _вмешать (этап 4) подменена')

    if выбрать('сплошь'):
        # `_сплошь` ядром (этап 4). Сверено побитово на 40 настоящих вызовах (`verify_spolsh.py`).
        _родные['_сплошь'] = укладка._сплошь
        _рс = укладка._сплошь

        def сплошь(xs, ys, веса, X, Y, D, ii, jj, _родная=_рс):
            return _сплошь(xs, ys, веса, X, Y, D, ii, jj, _родная)
        укладка._сплошь = сплошь
        print('  _сплошь (этап 4) подменена')

    if выбрать('тонбор'):
        # `тон_борозды` ядром (этап 5). Сверено побитово на 40 настоящих вызовах (`verify_tonbor.py`).
        from кисть import борозда as _б, числа as _ч
        _ТОНБОР_МОДУЛЬ = globals()
        _ТОНБОР_МОДУЛЬ['_ТОНБОР'] = {
            'тон0': float(_ч._БОР_ТОН[0]), 'тон1': float(_ч._БОР_ТОН[1]),
            'тон2': float(_ч._БОР_ТОН[2]), 'тон3': float(_ч._БОР_ТОН[3]),
            'т4': np.ascontiguousarray(_ч._БОР_ТОН[4], np.float64),
            'веса0': float(_ч._БОР_ТОН_ВЕС[0]), 'веса1': float(_ч._БОР_ТОН_ВЕС[1]),
            'веса2': float(_ч._БОР_ТОН_ВЕС[2]),
        }
        _родные['тон_борозды'] = _б.тон_борозды
        _рт = _б.тон_борозды
        новая = (lambda с, бор, профиль, масса, видно, недомес, ds, _р=_рт:
                  _тон_борозды(с, бор, профиль, масса, видно, недомес, ds, _р))
        _б.тон_борозды = новая
        if getattr(укладка, 'тон_борозды', None) is _рт:
            укладка.тон_борозды = новая
        print('  тон_борозды (этап 5) подменена')

    if выбрать('плёнка'):
        # `срастание.Струи.в_плёнку` ядром (этап 3): сбор и смешение пигментов по отсчётам.
        # Сверено побитово на 120 настоящих вызовах, обе ветки (`dump_plenka.py` + `verify_plenka.py`).
        # Метод ищется на классе в момент вызова (`струи.в_плёнку`) — подмена работает.
        from кисть import срастание as _ср, краска as _кр
        globals()['_ПЛ'] = {'полос2': 2 * int(_кр.ПОЛОС)}
        родной_в = _ср.Струи.в_плёнку
        _родные['в_плёнку'] = родной_в

        def в_плёнку(self, d, ц, i0, i1, f0, f1, г, ii, jj, край, _родная=родной_в):
            наш = _в_плёнку(self, d, ц, i0, i1, f0, f1, г, ii, jj, край, _родная,
                            lambda к: _ср.из_кс(к), _ПЛ['полос2'])   # из_кс — текущий в движке
            if ПРОВЕРКА:
                был = (None if getattr(self, 'обмен', None) is None
                       else np.array(self.обмен, np.float64, copy=True))
                эталон = _родная(self, d, ц, i0, i1, f0, f1, г, ii, jj, край)
                _сверка('в_плёнку', наш + (был,), эталон + (self.обмен,), 'n=%d' % d.size)
            return наш

        _ср.Струи.в_плёнку = в_плёнку
        print('  Струи.в_плёнку (этап 3) подменена')

    if выбрать('цикл') and ЦИКЛ:
        # ВЕСЬ цикл контактов мазка — одним вызовом ядра (`укладка._шаг_мазка`, `укладка:2551`).
        # Подмена по одному методу этого не давала: ~1500 накладных вызовов numpy на мазок
        # переезжали в ctypes и оставались. Здесь их нет.
        _родные['_шаг_мазка'] = getattr(укладка, '_шаг_мазка', None)
        укладка._шаг_мазка = шаг_контакта

    if выбрать('ноша') and os.environ.get('KIST_НОША', '1') != '0':
        # методы ищутся на классе в момент вызова — подмены `from … import` тут не мешают
        from кисть import срастание
        п_ноша = {'тянет3': float(срастание.Ч._СРАСТ_ТЯНЕТ[3])}
        П.update(тянет0=float(срастание.Ч._СРАСТ_ТЯНЕТ[0]))
        родной_перелив = срастание.Вал.перелив

        def перелив(self, c, новая, полная, чужая, кс_холста, место=None):
            return _перелив(self, c, новая, полная, чужая, кс_холста, родной_перелив, место)

        родной_сойти = срастание.Вал.сойти

        def сойти(self, c, уходит, кс_капли, струи, сыро):
            return _сойти(self, c, уходит, кс_капли, струи, сыро, родной_сойти, п_ноша)

        родная_в_каплю = срастание.Ноша.в_каплю

        def в_каплю(self, капля, кс_капли):
            return _в_каплю(self, капля, кс_капли, родная_в_каплю)

        срастание.Вал.сойти, срастание.Ноша.в_каплю = сойти, в_каплю
        срастание.Вал.перелив = перелив
        print('  Вал.сойти / Ноша.в_каплю / Вал.перелив подменены')

    if выбрать('валик') and os.environ.get('KIST_ВАЛИК', '1') != '0':
        # `_валик_бока` (укладка:1676) — первая перенесённая стадия хвоста мазка. Редкие ветки
        # (замыкание кромки) ядро отвергает — они остаются numpy; окна свёртки > 15 считает
        # ядро моделью BLAS-`ddot` (`dot_blas`) — все 450 снятых вызовов проходят им.
        _родные['_валик_бока'] = укладка._валик_бока
        _рв = _родные['_валик_бока']
        П['ВАЛ'] = np.ascontiguousarray(
            np.array(tuple(укладка.Ч._ВАЛИК) + tuple(укладка.Ч._ОСТРАЯ[:2]), np.float64))

        def валик_бока(D, с, к, p, расп, Вых, Hг, неровн, i0, i1, f0, f1, ds, W, густо, нет,
                       _родная=_рв):
            копия = D.copy() if ПРОВЕРКА else None   # ядро пишет в D на месте — эталон с берёг
            наш = _валик_бока(D, с, к, p, расп, Вых, Hг, неровн, i0, i1, f0, f1, ds, W, густо,
                              нет, _родная)
            if ПРОВЕРКА:
                _сверка('_валик_бока', наш,
                        _родная(копия, с, к, p, расп, Вых, Hг, неровн, i0, i1, f0, f1,
                                ds, W, густо, нет),
                        'n=%d nm=%d' % (D.shape[0], D.shape[1]))
            return наш
        укладка._валик_бока = валик_бока

    if выбрать('зона') and os.environ.get('KIST_ЗОНА', '1') != '0':
        # `_зона_кома` (укладка:1760) — вторая перенесённая стадия хвоста: окно конца хода,
        # зона кома, номера прядей и путь вдоль них. Ядро берёт все вызовы; ответ None —
        # и у ядра None (тот же счёт). Случайных чисел нет, входы только читаются.
        _родные['_зона_кома'] = укладка._зона_кома
        _rz = _родные['_зона_кома']
        if 'КОМ' not in П:
            П['КОМ'] = np.ascontiguousarray(np.array(tuple(укладка.Ч._КОМ), np.float64))

        def зона_кома(ком, D, Xл, Yл, u, bh, bw, W, V, _родная=_rz):
            наш = _зона_кома(ком, D, Xл, Yл, u, bh, bw, W, V, _родная)
            if ПРОВЕРКА:
                _сверка('_зона_кома', наш, _родная(ком, D, Xл, Yл, u, bh, bw, W, V),
                        'n=%d nm=%d W=%.1f' % (D.shape[0], D.shape[1], W))
            return наш
        укладка._зона_кома = зона_кома

    if выбрать('осел') and os.environ.get('KIST_ОСЕЛ', '1') != '0':
        # `_осел` (укладка:1847) — третья стадия: ком у конца хода оседает валом по прядям.
        # Ядро пишет полную копию плёнки (и цвета) в свои буферы; без изменений возвращает
        # те же массивы, что и оригинал. Цветная ветка (`одна=False`) покрыта синтетикой.
        _родные['_осел'] = укладка._осел
        _ro = _родные['_осел']
        if 'КОМ' not in П:
            П['КОМ'] = np.ascontiguousarray(np.array(tuple(укладка.Ч._КОМ), np.float64))

        def осел(V, цвет, W, зона, одна=False, _родная=_ro):
            нашV, нашц = _осел(V, цвет, W, зона, одна, _родная)
            if ПРОВЕРКА:
                этV, этц = _родная(V, цвет, W, зона, одна)
                _сверка('_осел', (нашV, нашц), (этV, этц),
                        'зона=%s' % (None if зона is None else зона[2].shape,))
            return нашV, нашц
        укладка._осел = осел

    if выбрать('сомкнут') and os.environ.get('KIST_СОМКНУТ', '1') != '0':
        # `_сомкнуть` (укладка:583) — четвёртая стадия: текучая плёнка затекает в низины
        # сухой краски под ней. Цикл растекания — ядро; рамка/наклон кромки/сборка — Python.
        _родные['_сомкнуть'] = укладка._сомкнуть
        _rs = _родные['_сомкнуть']
        П['СМЫК'] = np.ascontiguousarray(np.array(tuple(укладка.Ч._СМЫК), np.float64))

        def сомкнуть(V_р, низ, сух, текуче, разбавитель=0.0, _родная=_rs):
            наш = _сомкнуть(V_р, низ, сух, текуче, разбавитель, _родная)
            if ПРОВЕРКА:
                _сверка('_сомкнуть', наш, _родная(V_р, низ, сух, текуче, разбавитель),
                        'h=%d' % (V_р.shape[0],))
            return наш
        укладка._сомкнуть = сомкнуть

    if выбрать('просвет') and os.environ.get('KIST_ПРОСВЕТ', '1') != '0':
        # `Просвет.__init__` (срастание.py:39) и `Просвет.открыть` (:72) — стадия A-1 хвоста
        # мазка (`Stroke_tail_ХОД.md`): щели между прядями, перемычки через них и плёнка щели.
        # PCG-поток мазка (`укладка:2395`) двигает ядро; `задет`/состав странной формы — отказ.
        from кисть import срастание
        ПР = срастание.Ч._СРАСТ_ПРОСВЕТ
        П['ПРОСВЕТ'] = np.ascontiguousarray(np.array(
            [ПР[0][0], ПР[0][1], ПР[1][0], ПР[1][1], ПР[2], ПР[3], ПР[4], ПР[5]], np.float64))
        _родные['Просвет.__init__'] = срастание.Просвет.__init__
        _родные['Просвет.открыть'] = срастание.Просвет.открыть
        ри, ро = _родные['Просвет.__init__'], _родные['Просвет.открыть']

        def просвет_инит(self, rng, с, липн, уход, густо, N, ds, W, _родная=ри):
            был = _сост_из(rng.bit_generator) if ПРОВЕРКА else None
            _просвет_инит(self, rng, с, липн, уход, густо, N, ds, W, _родная)
            if ПРОВЕРКА:
                стал = _сост_из(rng.bit_generator)
                эт = срастание.Просвет.__new__(срастание.Просвет)
                _сост_в(rng.bit_generator, был)
                _родная(эт, rng, с, липн, уход, густо, N, ds, W)
                _сверка('Просвет.__init__', _поля_просвета(self) + (стал,),
                        _поля_просвета(эт) + (_сост_из(rng.bit_generator),),
                        'ns=%d nr=%d nm=%d' % (с.ns, с.nr, с.nm))
                _сост_в(rng.bit_generator, стал)
            return None

        def просвет_открыть(self, D, с, шир, тау_ds, задет=None, _родная=ро):
            сверять = ПРОВЕРКА and getattr(self, 'есть', False)
            был = self.затекла if сверять else None
            наш = _просвет_открыть(self, D, с, шир, тау_ds, задет, _родная)
            if сверять:
                на_выходе = (self.затекла, self.на_px, self.a, self.b)
                self.затекла = был                       # оригинал читает состояние ДО
                эталон = _родная(self, D, с, шир, тау_ds, задет)
                _сверка('Просвет.открыть', (наш,) + на_выходе,
                        (эталон, self.затекла, self.на_px, self.a, self.b),
                        'n=%d nm=%d %s' % (D.shape[0], D.shape[1],
                                           'задет' if задет is not None else ''))
                self.затекла, self.на_px, self.a, self.b = на_выходе
            return наш

        срастание.Просвет.__init__, срастание.Просвет.открыть = просвет_инит, просвет_открыть
        print('  Просвет.__init__ / Просвет.открыть (стадия A-1) подменены')

    if выбрать('враст') and os.environ.get('KIST_ВРАСТ', '1') != '0':
        # `Просвет.в_растр` (срастание.py:107) и `Вал.в_растр` (:476) — стадия A-1b: допись
        # точек плёнки щелей и вала за отсчётами следа. Замыкания `на_холст`/`вдоль` остаются
        # в Python: обвязка вызывает их сама и передаёт ядру готовые `X`,`Y` (`врозь`)
        _родные['Просвет.в_растр'] = срастание.Просвет.в_растр
        _родные['Вал.в_растр'] = срастание.Вал.в_растр
        рв, рл = _родные['Просвет.в_растр'], _родные['Вал.в_растр']

        def просвет_в_растр(self, xs, ys, веса, с, D, на_холст, отст, конч, цвета, i0, ax, ay,
                            расп, bx0, by0, расп0=None, вдоль=None, вкось=None, _родная=рв):
            наш = _просвет_в_растр(self, xs, ys, веса, с, D, на_холст, отст, конч, цвета, i0,
                                   ax, ay, расп, bx0, by0, расп0, вдоль, вкось, _родная)
            if ПРОВЕРКА:
                эт = _родная(self, xs, ys, веса, с, D, на_холст, отст, конч, цвета, i0, ax, ay,
                             расп, bx0, by0, расп0, вдоль, вкось)
                _сверка('Просвет.в_растр', (наш[0], наш[1]) + tuple(наш[2]),
                        (эт[0], эт[1]) + tuple(эт[2]),
                        'ns=%d к=%d' % (int(с.ns), len(наш[0]) - len(xs)))
            return наш

        def вал_в_растр(self, xs, ys, веса, с, W, на_холст, отст, i0, bx0, by0, _родная=рл):
            наш = _вал_в_растр(self, xs, ys, веса, с, W, на_холст, отст, i0, bx0, by0,
                               _родная, срастание)
            if ПРОВЕРКА:
                эт = _родная(self, xs, ys, веса, с, W, на_холст, отст, i0, bx0, by0)
                _сверка('Вал.в_растр', (наш[0], наш[1]) + tuple(наш[2]),
                        (эт[0], эт[1]) + tuple(эт[2]),
                        'nr=%d к=%d' % (int(с.nr), len(наш[0]) - len(xs)))
            return наш

        срастание.Просвет.в_растр, срастание.Вал.в_растр = просвет_в_растр, вал_в_растр
        print('  Просвет.в_растр / Вал.в_растр (стадия A-1b) подменены')

    if выбрать('разровнять') and os.environ.get('KIST_РАЗРАВН', '1') != '0':
        # `укладка._разровнять` (укладка.py:2083) — стадия A-2: разравнивание сырого рельефа под
        # кистью целиком, с `мягкая.ровно` и `укладка._несёт_сырость` (коробки r=8, перенос
        # влажности/схвата/цвета). Поля — кусок мазка; замыканий нет, чисел ядро не тратит
        _родные['укладка._разровнять'] = укладка._разровнять
        рр = _родные['укладка._разровнять']

        def разровнять(hо, wо, схо, Cо, Aо, wо_подв, трогает, мастихин, чистая, по_волосу,
                       _родная=рр):
            наш = _разровнять(hо, wо, схо, Cо, Aо, wо_подв, трогает, мастихин, чистая, по_волосу,
                              _родная)
            if ПРОВЕРКА:
                эт = _родная(hо, wо, схо, Cо, Aо, wо_подв, трогает, мастихин, чистая, по_волосу)
                _сверка('укладка._разровнять', наш, эт,
                        'h=%d w=%d %s' % (hо.shape[0], hо.shape[1],
                                          'чистая' if чистая else ''))
            return наш

        укладка._разровнять = разровнять
        print('  укладка._разровнять (стадия A-2) подменена')

    if выбрать('тело') and os.environ.get('KIST_А3', '1') != '0':
        # `положить_мазок` (укладка.py:2163–2869) — стадия A-3: копия тела в `stroke_body.py`,
        # перепривязанная к globals `кисть.укладка` (видит живые подмены). Само тело пока
        # питоновское — досвидетельствование копии и подготовка почвы для подсценариев
        # A-3a… (у каждого свой env-флаг внутри копии). ПРОВЕРКА: двойной прогон — копия
        # пишет слой, состояние откатано, родная считает то же, сверка полей слоя, ответа
        # и кисти. Слои любых видов (`Плитки` тоже: срез — копия, запись срезом).
        import stroke_body
        натв = stroke_body.закрепить(укладка)
        _родные['положить_мазок'] = укладка.положить_мазок
        рм = _родные['положить_мазок']
        _ПОЛЯ = ('толщина', 'покрытие', 'влажность', 'схват', 'цвет', 'текучая', 'пропуск')

        def _снял(слой):
            ответ = []
            for м in _ПОЛЯ:
                п = getattr(слой, м, None)
                if п is None:
                    ответ.append(None)
                elif isinstance(п, np.ndarray):
                    ответ.append(п.copy())
                elif type(п).__name__ == 'Плитки':
                    ответ.append(np.array(п[...]))
                else:
                    return None
            return ответ

        def _вернул(слой, снимок):
            for м, сн in zip(_ПОЛЯ, снимок):
                if сн is None:
                    setattr(слой, м, None)
                else:
                    getattr(слой, м)[...] = сн

        def _скаляр(v):
            return v is None or isinstance(v, (int, float, str, bool)) or (
                isinstance(v, tuple) and all(_скаляр(x) for x in v))

        def _неподменна(к):
            """снимок кисти безопасен, только если все поля — неизменяемый скаляр (кортеж
            тоже годится, лишь бы внутри не было массивов: их ядро правит на месте)."""
            return all(_скаляр(v) or isinstance(v, np.ndarray) for v in vars(к).values())

        def положить_мазок(слой, точки, краски, к, сид, *а, **кв):
            if not ПРОВЕРКА:
                return натв(слой, точки, краски, к, сид, *а, **кв)
            был = _снял(слой)
            if был is None or not _неподменна(к):
                ОХВАТ['положить_мазок без двойного прогона'] = ОХВАТ.get('положить_мазок без двойного прогона', 0) + 1
                return рм(слой, точки, краски, к, сид, *а, **кв)
            ОХВАТ['положить_мазок'] = ОХВАТ.get('положить_мазок', 0) + 1
            бки = {м: (v.copy() if isinstance(v, np.ndarray) else v) for м, v in vars(к).items()}
            кв_эт = dict(кв, почему=None, замер=None, перед_записью=None)
            наш = натв(слой, точки, краски, к, сид, *а, **кв)
            стал, кки = _снял(слой), {м: (v.copy() if isinstance(v, np.ndarray) else v)
                                      for м, v in vars(к).items()}
            _вернул(слой, был)
            vars(к).clear()
            vars(к).update(бки)
            эт = рм(слой, точки, краски, к, сид, *а, **кв_эт)
            наш = наш if isinstance(наш, tuple) else (наш,)
            эт_т = эт if isinstance(эт, tuple) else (эт,)
            # сверяем поля слоя, кисть и ответ мазка; `замер`/`почему`/`перед_записью` у
            # эталона подавлены — это диагностика, не результат мазка
            _сверка('положить_мазок', tuple(стал) + tuple(кки.get(m) for m in sorted(кки)) + наш,
                    tuple(_снял(слой)) + tuple(
                        (v.copy() if isinstance(v, np.ndarray) else v)
                        for m, v in ((m, vars(к).get(m)) for m in sorted(кки))) + эт_т,
                    'сид=%s' % (сид,))
            _вернул(слой, стал)
            vars(к).clear()
            vars(к).update(кки)
            return наш

        import кисть.кисть as км
        км.положить_мазок = укладка.положить_мазок = положить_мазок
        print('  положить_мазок (стадия A-3, копия тела) подменён')

        if os.environ.get('KIST_ЦВЕТ', '1') != '0':
            # A-3a: `цвет по гребням` (укладка.py:2761–2763) ядром `cvet_po_grebnyam_f64`.
            # Имя в globals `кисть.укладка` — копия тела подхватывает его тем же механизмом,
            # что и остальные подмены; при отказе ядра обвязка считает оригиналом.
            рц = _родные['цвет по гребням'] = _цвет_по_гребням_py

            def цвет(цвета, i0, i1, г, ii, jj, f0, f1, тон_бор):
                if not ПРОВЕРКА:
                    return _цвет_по_гребням(цвета, i0, i1, г, ii, jj, f0, f1, тон_бор, рц)
                наш = _цвет_по_гребням(цвета, i0, i1, г, ii, jj, f0, f1, тон_бор, рц)
                _сверка('цвет по гребням', наш, рц(цвета, i0, i1, г, ii, jj, f0, f1, тон_бор),
                        'отсчётов=%d' % len(jj))
                return наш

            укладка.МАЗОК_ЦВЕТ = цвет
            print('  цвет по гребням (стадия A-3a) подменён')


if __name__ == '__main__':
    print('kistbox:', DLL)
    print('ядра:', sorted(им for им in dir(б) if им.startswith(('box_', 'splat', 'blur'))))
