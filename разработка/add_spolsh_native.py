# -*- coding: utf-8 -*-
"""Подключает ядро `_сплошь` (этап 4) в native.py."""

import io

ПУТЬ = r'E:\Neural\aibrush-opt\разработка\native.py'

АРГТИПЫ = '''б.spolsh_f64.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
    ctypes.c_double, ctypes.c_double, ctypes.c_void_p,
]
б.spolsh_f64.restype = ctypes.c_int
'''

БЛОК = r'''
def _сплошь(xs, ys, веса, X, Y, D, ii, jj, родная):
    """`укладка._сплошь` ядром (`spolsh_f64`): ответы длиннее входов."""
    if (_РОВ is None or ii.size == 0
            or xs.dtype != np.float64 or ys.dtype != np.float64 or X.dtype != np.float64):
        return родная(xs, ys, веса, X, Y, D, ii, jj)
    nx, n0 = xs.size, ii.size
    n_str, nm = X.shape[0], X.shape[1] if X.ndim == 2 else 0
    всего_наиб = nx + n0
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
                       ctypes.byref(out_len))
    стало = int(out_len.value)
    if not код:
        # без изменений: движок возвращает вход как есть (те же массивы)
        return xs, ys, веса
    return (x_o[:стало], y_o[:стало], [w[:стало] for w in w_o])
'''

т = io.open(ПУТЬ, encoding='utf-8').read()

if 'б.spolsh_f64' not in т:
    метка = 'б.frame_u8.argtypes'
    if метка not in т:
        raise SystemExit('нет метки frame_u8')
    т = т.replace(метка, АРГТИПЫ + метка, 1)
    print('argtypes добавлены')

метка2 = '# --------------------------------------------------------------- маски плёнки'
if 'def _сплошь(xs, ys, веса, X, Y, D, ii, jj, родная)' not in т:
    т = т.replace(метка2, БЛОК + '\n' + метка2, 1)
    print('обёртка добавлена')

# подмена
метка3 = "    if выбрать('цикл') and ЦИКЛ:"
подмена = """    if выбрать('сплошь'):
        # `_сплошь` ядром (этап 4). Сверено побитово на 40 настоящих вызовах (`verify_spolsh.py`).
        _родные['_сплошь'] = укладка._сплошь
        _рс = укладка._сплошь

        def сплошь(xs, ys, веса, X, Y, D, ii, jj, _родная=_рс):
            return _сплошь(xs, ys, веса, X, Y, D, ii, jj, _родная)
        укладка._сплошь = сплошь
        print('  _сплошь (этап 4) подменена')

"""
if "выбрать('сплошь')" not in т:
    if метка3 in т:
        т = т.replace(метка3, подмена + метка3, 1)
        print('подмена добавлена')
    else:
        print('НЕТ метки цикла!')

io.open(ПУТЬ, 'w', encoding='utf-8', newline='').write(т)
print('готово')
