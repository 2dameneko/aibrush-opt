# -*- coding: utf-8 -*-
"""Патч `_сплошь` в native.py: границы ii/jj, C-непрерывность; иначе фолбэк. Правки точечные."""

import io

ПУТЬ = r'E:\Neural\aibrush-opt\разработка\native.py'
т = io.open(ПУТЬ, encoding='utf-8').read()

СТАРЫЙ_IF = (
    "    if (_РОВ is None or ii.size == 0\n"
    "            or xs.dtype != np.float64 or ys.dtype != np.float64 or X.dtype != np.float64):\n"
    "        return родная(xs, ys, веса, X, Y, D, ii, jj)\n"
    "    nx, n0 = xs.size, ii.size\n"
    "    n_str, nm = X.shape[0], X.shape[1] if X.ndim == 2 else 0"
)

НОВЫЙ_IF = (
    "    if _РОВ is None or ii.size == 0:\n"
    "        return родная(xs, ys, веса, X, Y, D, ii, jj)\n"
    "    if (xs.dtype != np.float64 or ys.dtype != np.float64\n"
    "            or X.dtype != np.float64 or X.ndim != 2\n"
    "            or not X.flags['C_CONTIGUOUS'] or not Y.flags['C_CONTIGUOUS']\n"
    "            or not D.flags['C_CONTIGUOUS']\n"
    "            or ii.dtype != np.int64 or jj.dtype != np.int64\n"
    "            or not ii.flags['C_CONTIGUOUS'] or not jj.flags['C_CONTIGUOUS']):\n"
    "        return родная(xs, ys, веса, X, Y, D, ii, jj)\n"
    "    nx, n0 = xs.size, ii.size\n"
    "    n_str, nm = X.shape[0], X.shape[1]\n"
    "    if ii.min() < 0 or ii.max() >= n_str or jj.min() < 0 or jj.max() >= nm:\n"
    "        return родная(xs, ys, веса, X, Y, D, ii, jj)"
)

if СТАРЫЙ_IF not in т:
    print('нет старого блока if')
else:
    т = т.replace(СТАРЫЙ_IF, НОВЫЙ_IF, 1)
    io.open(ПУТЬ, 'w', encoding='utf-8', newline='').write(т)
    print('патч границ применён')