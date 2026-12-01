# -*- coding: utf-8 -*-
"""Побитовая сверка масок Rust с движком на НАСТОЯЩИХ вызовах (`dump_masks.py` → `out/mask_dump.npz`).

    python dump_masks.py --side 300 --limit 300        # снимок
    python verify_masks.py                              # сверка
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б.frame_u8.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
                       ctypes.c_void_p]
б.frame_u8.restype = ctypes.c_int
б.circle_u8.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
                        ctypes.c_void_p]
б.flood_u8.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
                       ctypes.c_size_t, ctypes.c_void_p]
б.meniscus_u8.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
                          ctypes.c_void_p]
б.holes_u8.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
                       ctypes.c_void_p]
б.holes_u8.restype = ctypes.c_int
б.seam_u8.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                      ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double, ctypes.c_void_p]
б.seam_u8.restype = ctypes.c_int


def _у(a):
    return ctypes.c_void_p(a.ctypes.data)


def _б8(a):
    """bool/uint8 массив, C-непрерывный."""
    return np.ascontiguousarray(a.view(np.uint8) if a.dtype == np.bool_ else a, np.uint8)


def сверка(имя, наше, эталон):
    if isinstance(наше, tuple):
        ок = all(np.array_equal(a, b) for a, b in zip(наше, эталон))
    else:
        ок = наше.shape == эталон.shape and np.array_equal(наше, эталон)
    return ок


стат = {к: [0, 0] for к in ('рамка', 'круг', 'мениск', 'дыры', 'разлить', 'шов', 'сравнять_шов')}
данные = np.load(os.path.join(ЗДЕСЬ, 'out', 'mask_dump.npz'))

# ---------------------------------------------------------------- рамка
i = 0
while 'рамка_%d_0' % i in данные:
    a = данные['рамка_%d_0' % i]
    поле = int(данные['рамка_%d_1' % i])
    есть = int(данные['рамка_%d_2' % i])
    эталон = (int(данные['рамка_%d_3' % i]), int(данные['рамка_%d_4' % i]),
              int(данные['рамка_%d_5' % i]), int(данные['рамка_%d_6' % i]))
    буф = np.zeros(4, np.int64)
    код = б.frame_u8(_у(_б8(a)), a.shape[0], a.shape[1], поле, _у(буф))
    стат['рамка'][0] += 1
    ок = (код == есть) and (not есть or tuple(int(v) for v in буф) == эталон)
    if not ок:
        стат['рамка'][1] += 1
        if стат['рамка'][1] <= 3:
            print('!! рамка %d: наш %s/%s · эталон %s/%s' % (i, код, tuple(буф), есть, эталон))
    i += 1

# ---------------------------------------------------------------- круг
i = 0
while 'круг_%d_0' % i in данные:
    a = данные['круг_%d_0' % i]
    R = float(данные['круг_%d_1' % i])
    эталон = данные['круг_%d_2' % i].astype(bool)
    out = np.zeros(a.shape, np.uint8)
    б.circle_u8(_у(_б8(a)), a.shape[0], a.shape[1], R, _у(out))
    стат['круг'][0] += 1
    if not np.array_equal(out.astype(bool), эталон):
        стат['круг'][1] += 1
        if стат['круг'][1] <= 3:
            print('!! круг %d: R=%s · расхождений %d из %d' % (
                i, R, int((out.astype(bool) != эталон).sum()), эталон.size))
    i += 1

# ---------------------------------------------------------------- мениск
i = 0
while 'мениск_%d_0' % i in данные:
    п = данные['мениск_%d_0' % i]
    R = float(данные['мениск_%d_1' % i])
    эталон = данные['мениск_%d_2' % i].astype(bool)
    out = np.zeros(п.shape, np.uint8)
    б.meniscus_u8(_у(_б8(п)), п.shape[0], п.shape[1], R, _у(out))
    стат['мениск'][0] += 1
    if not np.array_equal(out.astype(bool), эталон):
        стат['мениск'][1] += 1
        if стат['мениск'][1] <= 3:
            print('!! мениск %d: R=%s · расхождений %d из %d' % (
                i, R, int((out.astype(bool) != эталон).sum()), эталон.size))
    i += 1

# ---------------------------------------------------------------- дыры
i = 0
while 'дыры_%d_0' % i in данные:
    п = данные['дыры_%d_0' % i]
    R = float(данные['дыры_%d_1' % i])
    есть = int(данные['дыры_%d_2' % i])
    эталон = данные['дыры_%d_3' % i].astype(bool)
    out = np.zeros(п.shape, np.uint8)
    код = б.holes_u8(_у(_б8(п)), п.shape[0], п.shape[1], R, _у(out))
    стат['дыры'][0] += 1
    ок = (код == есть) and np.array_equal(out.astype(bool), эталон)
    if not ок:
        стат['дыры'][1] += 1
        if стат['дыры'][1] <= 3:
            print('!! дыры %d: R=%s · наш %d/%s · расхождений %d' % (
                i, R, код, есть, int((out.astype(bool) != эталон).sum())))
    i += 1

# ---------------------------------------------------------------- разлить
i = 0
while 'разлить_%d_0' % i in данные:
    зерно = данные['разлить_%d_0' % i]
    где = данные['разлить_%d_1' % i]
    проходов = int(данные['разлить_%d_2' % i])
    эталон = данные['разлить_%d_3' % i].astype(bool)
    out = np.zeros(зерно.shape, np.uint8)
    б.flood_u8(_у(_б8(зерно)), _у(_б8(где)), зерно.shape[0], зерно.shape[1], проходов, _у(out))
    стат['разлить'][0] += 1
    if not np.array_equal(out.astype(bool), эталон):
        стат['разлить'][1] += 1
        if стат['разлить'][1] <= 3:
            print('!! разлить %d: проходов=%d · расхождений %d из %d' % (
                i, проходов, int((out.astype(bool) != эталон).sum()), эталон.size))
    i += 1

# ---------------------------------------------------------------- шов
i = 0
while 'шов_%d_0' % i in данные:
    своя = данные['шов_%d_0' % i]
    чужая = данные['шов_%d_1' % i]
    след_св = данные['шов_%d_2' % i]
    след_ч = данные['шов_%d_3' % i]
    W = float(данные['шов_%d_4' % i])
    есть = int(данные['шов_%d_5' % i])
    эталон = данные['шов_%d_6' % i].astype(bool)
    out = np.zeros(своя.shape, np.uint8)
    код = б.seam_u8(_у(_б8(своя)), _у(_б8(чужая)), _у(_б8(след_св)), _у(_б8(след_ч)),
                    своя.shape[0], своя.shape[1], W, _у(out))
    стат['шов'][0] += 1
    ок = (код == есть) and np.array_equal(out.astype(bool), эталон)
    if not ок:
        стат['шов'][1] += 1
        if стат['шов'][1] <= 4:
            print('!! шов %d: W=%s · наш %d/%s · расхождений %d из %d' % (
                i, W, код, есть, int((out.astype(bool) != эталон).sum()), эталон.size))
    i += 1

print('\nмаски — сверка с оригиналом:')
плохо = False
for к, (всего, бед) in стат.items():
    if всего:
        print('   %-14s вызовов %5d · несовпало %d %s' % (к, всего, бед, '✓' if бед == 0 else '✗'))
        плохо |= бед != 0
sys.exit(1 if плохо else 0)
