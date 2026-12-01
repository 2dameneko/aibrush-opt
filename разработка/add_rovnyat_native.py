# -*- coding: utf-8 -*-
"""Подключает `_ровнять` (этап 2) в native.py: argtypes ядра + обёртка с колбэками numpy."""

import io

ПУТЬ = r'E:\Neural\aibrush-opt\разработка\native.py'

АРГТИПЫ = '''б.parnaya_summ_f64.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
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
'''

ОБЁРТКА = r'''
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
    цвет[...] = цк
    return (v2, ушло if код else None)

'''

метка = '# --------------------------------------------------------------- маски плёнки'

т = io.open(ПУТЬ, encoding='utf-8').read()
if 'б.rovnyat_f64' not in т:
    т = т.replace('б.frame_u8.argtypes', АРГТИПЫ + 'б.frame_u8.argtypes', 1)
    print('argtypes добавлены')

if '_РОВНАЯ_ЯДРА' not in т and 'ВКС_ГЛ, ИКС_ГЛ = None, None' not in т:
    т = т.replace(метка, ОБЁРТКА + метка, 1)
    print('обёртка добавлена')

# подключить в поставить: после масок
метка_пост = "    if выбрать('цикл') and ЦИКЛ:"
подмена = '''    if выбрать('ровнять'):
        # `_ровнять` целиком ядром (этап 2). Сверено побитово на 40 настоящих вызовах (`verify_rovnyat.py`).
        модуль = globals()
        from кисть import краска as _кра
        модуль['_РОВ'] = {
            'ровно': float(укладка.Ч._РОВНО), 'ровно_щель': float(укладка.Ч._РОВНО_ЩЕЛЬ),
            'мениск': tuple(float(v) for v in укладка.Ч._МЕНИСК),
            'ровно_тон': float(укладка.Ч._РОВНО_ТОН), 'полос': int(_кра.ПОЛОС),
            'пол': float(_кра._ПОЛ), 'потолок': float(_кра._ПОТОЛОК),
            'рассеяние': float(_кра._РАССЕЯНИЕ0), 'в_кс': _кра.в_кс, 'из_кс': _кра.из_кс,
        }
        модуль['ВКС_ГЛ'] = _цвет_cb('в', модуль['_РОВ'])
        модуль['ИКС_ГЛ'] = _цвет_cb('из', модуль['_РОВ'])
        _родные['_ровнять'] = укладка._ровнять
        _рр = укладка._ровнять

        def ровнять(V, цвет, W, доля, тау, рядом=None, ц_рядом=None, трогает=None, след=None,
                    краски=None, _родная=_рр):
            наш = _ровнять(V, цвет, W, доля, тау, рядом, ц_рядом, трогает, след, краски, _родная)
            return наш
        укладка._ровнять = ровнять
        print('  _ровнять (этап 2) подменена')

'''
if "выбрать('ровнять')" not in т:
    т = т.replace(метка_пост, подмена + метка_пост, 1)
    print('подмена добавлена')

io.open(ПУТЬ, 'w', encoding='utf-8', newline='').write(т)
print('готово')
