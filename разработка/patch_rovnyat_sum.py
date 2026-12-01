# -*- coding: utf-8 -*-
"""Патч rovnyat.rs: суммы считаются через колбэк numpy (np.sum), а не своим parная_сумма.

Причина: np.sum(float64) в numpy не всегда pairwise — на разных длинах выбирается SIMD-путь
(проверено probe_sum_models.py: n=9030 совпал с SIMD-2, n=89680 с 8-акк). Чтобы остаться
побитовым, отдаём каждую редукцию в numpy через колбэк `(*const f64, usize) -> f64`.
"""

import io
import re

ПУТЬ = r'E:\Neural\aibrush-opt\разработка\kistbox\src\rovnyat.rs'
т = io.open(ПУТЬ, encoding='utf-8').read()

# 1. Добавляем helper и параметр sum_fn после импорта.
новый_импорт = 'use crate::{зажать, каналы, каналы2, максимум, один, параная_сумма, три};'
т = т.replace(новый_импорт, 'use crate::{зажать, каналы, каналы2, максимум, один, три};')

хелпер = '''
/// Тип колбэка сумм: `np.sum` на непрерывном буфере float64 (побитовый эталон numpy).
type SumFn = extern "C" fn(*const f64, usize) -> f64;

/// Сумма буфера: колбэком numpy, если задан, иначе `parная_сумма` (для стенда без колбэка).
unsafe fn сумма(buf: &[f64], cb: *const ()) -> f64 {
    if cb.is_null() {
        crate::parная_сумма(buf)
    } else {
        let f: SumFn = std::mem::transmute(cb);
        f(buf.as_ptr(), buf.len())
    }
}
'''
т = т.replace('/// Python `round` (банковское', хелпер + '\n/// Python `round` (банковское')

# 2. Добавляем sum_cb в список аргументов.
т = т.replace('    obr_t: *const f64,          // ОБРАТНО.T (полос, 3), плоский\n) -> i32 {',
              '    obr_t: *const f64,          // ОБРАТНО.T (полос, 3), плоский\n'
              '    sum_cb: *const (),          // np.sum по непрерывному буферу (NULL — свой pairwise)\n) -> i32 {')

# 3. Заменяем все parная_сумма(&x) на сумма(&x, sum_cb)
т = re.sub(r'parная_сумма\(&([а-яА-Яёнa-zA-Z_0-9]+)\)', r'сумма(&\1, sum_cb)', т)

io.open(ПУТЬ, 'w', encoding='utf-8', newline='\n').write(т)
print('патч применён')
