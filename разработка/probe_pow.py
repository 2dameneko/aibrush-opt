# -*- coding: utf-8 -*-
"""Совпадает ли `pow`/`exp` Си-рантайма из DLL с `np.power`/`np.exp` побитово.

Ядро цикла считает `_сыт` как `зажать(...) ** степень` и `своя` как `exp(-лёгкая*сыт)`; если
рантайм-ные `pow`/`exp` дают другой последний бит, расходится весь мазок. Проверяем на реальных
аргументах (значения из снимка) и на сетке.

    python probe_pow.py
"""
import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)
import native                                                   # noqa: E402

б = native.б
б.pow_exp_f64.argtypes = [ctypes.c_void_p] * 3 + [ctypes.c_size_t] * 2


def наш(x, y, режим):
    x = np.ascontiguousarray(x, np.float64)
    y = np.ascontiguousarray(y, np.float64) if y is not None else np.zeros_like(x)
    out = np.empty_like(x)
    б.pow_exp_f64(x.ctypes.data, y.ctypes.data, out.ctypes.data, режим, x.size)
    return out


def сверить(имя, его, наше):
    плохие = ~(его == наше)
    print('%-22s расходится %5d из %d · макс разность %.3e'
          % (имя, int((плохие & ~(np.isnan(его) & np.isnan(наше))).sum()), его.size,
             0.0 if not плохие.any() else float(np.abs(его - наше)[плохие].max())))
    if плохие.any():
        i = int(np.nonzero(плохие.ravel())[0][0])
        print('   пример: наше %r его %r' % (наше.ravel()[i], его.ravel()[i]))


def main():
    x = np.linspace(1e-6, 2.0, 20000)
    сверить('exp(x)', np.exp(-x), наш(-x, None, 1))
    for степень in (1.0, 1.25, 1.5, 2.0, 3.0):
        сверить('x ** %s' % степень, np.power(x, степень), наш(x, np.full_like(x, степень), 0))
    # реальные аргументы `_сыт`: заряд/полный в [0..1,25], степень — дробная
    rng = np.random.default_rng(5)
    z = rng.random(50000) * 1.25
    e = 1.0 + (np.array([0.3, 0.5, 0.7]) - 1.0) * rng.random(1)
    степень = float(e[0])
    сверить('x ** %.6f (реальный)' % степень, np.power(z, степень),
            наш(z, np.full_like(z, степень), 0))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
