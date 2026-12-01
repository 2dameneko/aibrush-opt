# -*- coding: utf-8 -*-
"""Подключает ядро `_вмешать` (этап 4) в native.py: argtypes + обёртка с колбэками цвета."""

import io

ПУТЬ = r'E:\Neural\aibrush-opt\разработка\native.py'

АРГТИПЫ = '''б.vmeshat_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
                        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                        ctypes.c_void_p, ctypes.c_void_p]
б.vmeshat_f64.restype = ctypes.c_int
'''

БЛОК = r'''
def _вмешать(V, вмешано, ц_нов, Cо, eps, родная):
    """`укладка._вмешать` ядром (`vmeshat_f64`): цвет — колбэками numpy тех же массивов."""
    if _РОВ is None:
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
    б.vmeshat_f64(_у(Vк), _у(вмешано) if вмешано is not None else None, _у(цнк), _у(cок),
                  h, w, float(eps), _у(m), _у(цв), _РОВ['полос'], ВКС_ГЛ, ИКС_ГЛ)
    return m, цв
'''

т = io.open(ПУТЬ, encoding='utf-8').read()

if 'б.vmeshat_f64' not in т:
    метка = 'б.frame_u8.argtypes'
    if метка not in т:
        raise SystemExit('нет метки frame_u8')
    т = т.replace(метка, АРГТИПЫ + метка, 1)
    print('argtypes добавлены')

метка2 = '# --------------------------------------------------------------- маски плёнки'
if 'def _вмешать(V, вмешано, ц_нов, Cо, eps, родная)' not in т:
    т = т.replace(метка2, БЛОК + '\n' + метка2, 1)
    print('обёртка добавлена')

метка3 = "    if выбрать('цикл') and ЦИКЛ:"
подмена = """    if выбрать('вмешать'):
        # `_вмешать` ядром (этап 4): цвет — колбэками numpy. Сверено побитово на 125 настоящих
        # вызовах (`verify_vmeshat.py`).
        _родные['_вмешать'] = укладка._вмешать
        _рв = укладка._вмешать

        def вмешать(V, вмешано, ц_нов, Cо, eps, _родная=_рв):
            return _вмешать(V, вмешано, ц_нов, Cо, eps, _родная)
        укладка._вмешать = вмешать
        print('  _вмешать (этап 4) подменена')

"""

if "выбрать('вмешать')" not in т:
    if метка3 in т:
        т = т.replace(метка3, подмена + метка3, 1)
        print('подмена добавлена')
    else:
        print('НЕТ метки цикла!')

io.open(ПУТЬ, 'w', encoding='utf-8', newline='').write(т)
print('готово')
