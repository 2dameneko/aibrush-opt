# -*- coding: utf-8 -*-
"""Почему из_кс в моём ядре расходится: сравниваем мой inline (mul_add) с ks_mid_f64+mm_f64."""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б.mm_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                     ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]
б.ks_mid_f64.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
                         ctypes.c_double, ctypes.c_void_p]
б.clip_f64.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_double,
                       ctypes.c_double]

sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))
from кисть import краска                                       # noqa: E402

ОБР_Т = np.ascontiguousarray(краска.ОБРАТНО.T)

ms = 0.02420247250998609420
mc = 0.18950811188220978432
смесь = np.zeros((1, 24), np.float64)
смесь[0, :] = np.load(os.path.join(ЗДЕСЬ, 'out', 'rovnyat_full.npz'))['V_18'][:24]  # заглушка

# возьмём реальную смесь из probe_seam_pix: пересчитаем там же
п = np.load(os.path.join(ЗДЕСЬ, 'out', 'rovnyat_full.npz'))
# проще: сохраним смесь в файл из probe_seam_pix — здесь воспроизведём руками через numpy


# вместо ручного воспроизведения: берём смесь из кэша probe (если есть файл seam18.npy)
ф = os.path.join(ЗДЕСЬ, 'out', 'seam18.npy')
if os.path.exists(ф):
    смесь = np.load(ф).reshape(1, -1)
else:
    raise SystemExit('нет out/seam18.npy — сначала запусти probe_seam_pix')

кс = np.ascontiguousarray(смесь, np.float64)


def яд_из_кс(кс):
    n = кс.shape[0]
    x = np.empty((n, 12), np.float64)
    б.ks_mid_f64(кс.ctypes.data, n, 12, краска._ПОЛ, краска._ПОТОЛОК, x.ctypes.data)
    m = np.empty((n, 3), np.float64)
    б.mm_f64(x.ctypes.data, ОБР_Т.ctypes.data, m.ctypes.data, n, 12, 3, 2)
    out = np.empty((n, 3), np.float64)
    б.clip_f64(m.ctypes.data, out.ctypes.data, out.size, 0.0, 1.0)
    return out


# мой inline из_кс_один — тот же путь, но руками
пол = краска._ПОЛ
пот = краска._ПОТОЛОК
масштаб = пот - пол
x = np.zeros(12)
for k in range(12):
    kk = max(кс[0, k], 0.0)
    ss = max(кс[0, 12 + k], 1e-9)
    q = kk / ss
    r = (1.0 + q) - np.sqrt(q * q + 2.0 * q)
    x[k] = (r - пол) / масштаб
m = np.zeros(3)
for j in range(3):
    s = 0.0
    for k in range(12):
        s = np.fma(x[k], ОБР_Т[k, j], s) if False else s  # numpy FMA нет
    m[j] = s

print('ks_mid+mm:', яд_из_кс(кс)[0])
print('эталон краска.из_кс:', краска.из_кс(кс)[0])
print('x:', x[:6])
