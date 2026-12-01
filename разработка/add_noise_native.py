# -*- coding: utf-8 -*-
"""Подключает ядро `_шум` (этап 5) в native.py: argtypes + обёртка с состоянием RNG."""

import io

ПУТЬ = r'E:\Neural\aibrush-opt\разработка\native.py'

АРГТИПЫ = '''б.noise_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
                       ctypes.c_double]
б.noise_f64.restype = None
'''

БЛОК = r'''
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
'''

т = io.open(ПУТЬ, encoding='utf-8').read()

if 'б.noise_f64' not in т:
    метка = 'б.frame_u8.argtypes'
    if метка not in т:
        raise SystemExit('нет метки frame_u8')
    т = т.replace(метка, АРГТИПЫ + метка, 1)
    print('argtypes добавлены')

метка2 = '# --------------------------------------------------------------- маски плёнки'
if '_М64 = (1 << 64) - 1' not in т:
    т = т.replace(метка2, БЛОК + '\n' + метка2, 1)
    print('обёртка добавлена')

метка3 = "    if выбрать('цикл') and ЦИКЛ:"
подмена = """    if выбрать('шум'):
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
        _пр._шум = сделать        print('  _шум (этап 5) подменена в: %s' % ', '.join(sorted(
            m.split('.')[-1] for m in тронутые)))

"""

if "выбрать('шум')" not in т:
    if метка3 in т:
        т = т.replace(метка3, подмена + метка3, 1)
        print('подмена добавлена')
    else:
        print('НЕТ метки цикла!')

io.open(ПУТЬ, 'w', encoding='utf-8', newline='').write(т)
print('готово')
