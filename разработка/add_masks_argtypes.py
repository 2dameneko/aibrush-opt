# -*- coding: utf-8 -*-
"""Добавляет argtypes масок в native.py (проверка по 'frame_u8.argtypes')."""

import io

ПУТЬ = r'E:\Neural\aibrush-opt\разработка\native.py'

АРГТИПЫ = '''б.frame_u8.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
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
'''

т = io.open(ПУТЬ, encoding='utf-8').read()
if 'frame_u8.argtypes' in т:
    print('уже есть')
    raise SystemExit(0)
метка = "assert б.ping() == 7"
if метка not in т:
    raise SystemExit('нет метки ping')
т = т.replace(метка, АРГТИПЫ + '\n' + метка, 1)
io.open(ПУТЬ, 'w', encoding='utf-8', newline='').write(т)
print('argtypes добавлены')
