# -*- coding: utf-8 -*-
"""Патч rovnyat.rs: `в_кс`/`из_кс` — через колбэки numpy МАССИВАМИ (не по пикселю).

Причина: BLAS-порядок numpy меняется с размером (gemv для n=1, dgemm для n>=2, разные блоки).
Угадывать его нельзя — отдаём цветовые шаги numpy. Тогда они побитовы по построению, а все
свёртки/суммы/маски остаются в Rust.
"""

import io
import re

ПУТЬ = r'E:\Neural\aibrush-opt\разработка\kistbox\src\rovnyat.rs'
т = io.open(ПУТЬ, encoding='utf-8').read()

# --- типы колбэков цвета
колбэк = '''
/// Колбэк `краска.в_кс`: rgb (n,3) C-непрерывный → кс (n, 2·полос), `out`.
type VksFn = extern "C" fn(*const f64, usize, usize, *mut f64);
/// Колбэк `краска.из_кс`: кс (n, 2·полос) → rgb (n, 3), `out`.
type IksFn = extern "C" fn(*const f64, usize, usize, *mut f64);

unsafe fn в_кс_массив(rgb: *const f64, n: usize, полос: usize, cb: *const (), out: *mut f64) {
    if n == 0 {
        return;
    }
    let f: VksFn = std::mem::transmute(cb);
    f(rgb, n, полос, out);
}

unsafe fn из_кс_массив(кс: *const f64, n: usize, полос: usize, cb: *const (), out: *mut f64) {
    if n == 0 {
        return;
    }
    let f: IksFn = std::mem::transmute(cb);
    f(кс, n, полос, out);
}
'''
т = т.replace('/// Тип колбэка сумм', колбэк + '\n/// Тип колбэка сумм')

# --- убираем одиночные в_кс_один/из_кс_один: заменяем их на массовые колбэк-вызовы
# (удаляем обе функции по маркеру и экспорты)
т = re.sub(r'/// `краска\.в_кс` для ОДНОГО пикселя.*?(?=/// `краска\.из_кс` для ОДНОГО пикселя)', '', т, flags=re.S)
т = re.sub(r'/// `краска\.из_кс` для ОДНОГО пикселя.*?(?=/// `укладка\._ровнять\(V, цвет)', '', т, flags=re.S)
т = re.sub(r'/// Экспорт одного пикселя `в_кс` / `из_кс`.*?$', '', т, flags=re.S)

io.open(ПУТЬ, 'w', encoding='utf-8', newline='\n').write(т)
print('колбэки цвета вставлены, одиночные удалены')
