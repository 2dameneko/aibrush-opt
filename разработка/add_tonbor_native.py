# -*- coding: utf-8 -*-
"""Подключает ядро `тон_борозды` (этап 5) в native.py."""

import io

ПУТЬ = r'E:\Neural\aibrush-opt\разработка\native.py'

АРГТИПЫ = '''б.ton_borozdy_f64.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
    ctypes.c_double, ctypes.c_double,
    ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_void_p,
    ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_void_p,
]
б.ton_borozdy_f64.restype = None
'''

БЛОК = r'''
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
'''

т = io.open(ПУТЬ, encoding='utf-8').read()

if 'б.ton_borozdy_f64' not in т:
    метка = 'б.frame_u8.argtypes'
    if метка not in т:
        raise SystemExit('нет метки frame_u8')
    т = т.replace(метка, АРГТИПЫ + метка, 1)
    print('argtypes добавлены')

метка2 = '# --------------------------------------------------------------- маски плёнки'
if 'def _тон_борозды(с, бор, профиль, масса, видно, недомес, ds, родная)' not in т:
    т = т.replace(метка2, БЛОК + '\n' + метка2, 1)
    print('обёртка добавлена')

метка3 = "    if выбрать('цикл') and ЦИКЛ:"
подмена = """    if выбрать('тонбор'):
        # `тон_борозды` ядром (этап 5). Сверено побитово на 40 настоящих вызовах (`verify_tonbor.py`).
        from кисть import борозда as _б, числа as _ч
        _ТОНБОР_МОДУЛЬ = globals()        _ТОНБОР_МОДУЛЬ['_ТОНБОР'] = {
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

"""

if "выбрать('тонбор')" not in т:
    if метка3 in т:
        т = т.replace(метка3, подмена + метка3, 1)
        print('подмена добавлена')
    else:
        print('НЕТ метки цикла!')

io.open(ПУТЬ, 'w', encoding='utf-8', newline='').write(т)
print('готово')
