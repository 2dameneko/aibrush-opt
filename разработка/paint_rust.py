"""Тот же прогон, но горячие функции движка заменены на Rust (`kistbox`) — см. `native.py`.

Это честная картина «что даст листу нативное ядро»: подмена на месте, движок не тронут, остальное
считается как обычно.

    python paint_rust.py --src ... --out ... --side 1400 --seed 5 --stages 1234 --fast

Подменяются: `_коробка`, `_коробка_цвет` (свёртки), `_брызги_разом` (раскладка отсчётов 3×3),
`_размыть` ([1 2 1]/4). Каждая замена проверяется побитово — `verify_native.py`.

Переменные: `KIST_F32=1` — свёртки во float32 (ещё ×1,9 к ядру, ошибка 5·10⁻⁷ относительных при
допуске движка 1·10⁻⁴); `NATIVE_ПРОВЕРКА=1` — сверять с оригиналом на каждом вызове (медленно);
`KIST_NATIVE=коробка,цвет` — подменить только часть.
"""
import os
import sys

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)
sys.path.insert(0, os.environ.get('AIBRUSH_ENGINE') or os.path.join(
    os.path.dirname(ЗДЕСЬ), 'движок'))

import native                                                # noqa: E402
import paint_copy2 as pc                                     # noqa: E402

if __name__ == '__main__':
    части = os.environ.get('KIST_NATIVE', '')
    native.поставить(только=tuple(x for x in части.split(',') if x) or None)
    print('нативные ядра:', native.DLL, '· ping =', native.б.ping())
    pc.main()
    native.отчёт()
