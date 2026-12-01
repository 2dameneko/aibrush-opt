# -*- coding: utf-8 -*-
"""Добавляет argtypes масок и подмену в `поставить` в native.py."""

import io

ПУТЬ = r'E:\Neural\aibrush-opt\разработка\native.py'

АРГТИПЫ = '''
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
б.rng_new.argtypes = [ctypes.c_uint64, ctypes.c_void_p, ctypes.c_size_t]
б.rng_new.restype = ctypes.c_void_p
'''

ПОДМЕНА = '''    if выбрать('маски'):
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

'''

т = io.open(ПУТЬ, encoding='utf-8').read()

метка = 'assert б.ping() == 7'
if 'б.frame_u8' not in т:
    т = т.replace(метка, АРГТИПЫ.lstrip('\n') + '\n' + метка, 1)
    print('argtypes добавлены')

метка2 = "    if выбрать('цикл') and ЦИКЛ:"
if "выбрать('маски')" not in т:
    т = т.replace(метка2, ПОДМЕНА + метка2, 1)
    print('подмена добавлена')

io.open(ПУТЬ, 'w', encoding='utf-8', newline='').write(т)
print('готово')
