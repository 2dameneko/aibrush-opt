# -*- coding: utf-8 -*-
"""Пишет таблицы зиккурата в модуль `kistbox/src/ziggurat.rs` — значения 1-в-1 из numpy.

Источник: numpy `random/src/distributions/ziggurat_constants.h` (скачан как `.h.tmp`).
"""
import io
import re

ИЗ = r'E:\Neural\aibrush-opt\разработка\kistbox\src\ziggurat_constants.h.tmp'
ВЫХОД = r'E:\Neural\aibrush-opt\разработка\kistbox\src\ziggurat_tables.rs'
ОБРАТНАЯ = r'E:\Neural\aibrush-opt\разработка\kistbox\src\ziggurat_rev.rs'

текст = io.open(ИЗ, encoding='utf-8').read()


def взять(имя, тип):
    m = re.search(r'static const %s %s\[\]\s*=\s*\{([^}]*)\}' % (тип, имя), текст, re.S)
    тело = m.group(1)
    if тип == 'uint64_t':
        return [int(x, 16) for x in re.findall(r'0x([0-9A-Fa-f]+)', тело)]
    return [float(x) for x in re.findall(r'[-+]?\d+\.\d+(?:[eE][-+]?\d+)?', тело)]


def конст(имя):
    m = re.search(r'static const double %s\s*=\s*([-0-9.eE+]+)' % имя, текст)
    return float(m.group(1))


ki = взять('ki_double', 'uint64_t')
wi = взять('wi_double', 'double')
fi = взять('fi_double', 'double')
ke = взять('ke_double', 'uint64_t')
we = взять('we_double', 'double')

assert len(ki) == 256 == len(wi) == len(fi) == len(ke) == len(we), (
    len(ki), len(wi), len(fi), len(ke), len(we))


def массив(строки, имя, тип, значения, формат, по=6):
    строки.append('pub static %s: [%s; %d] = [' % (имя, тип, len(значения)))
    кусок = []
    for v in значения:
        кусок.append(формат % v)
        if len(кусок) == по:
            строки.append('    ' + ', '.join(кусок) + ',')
            кусок = []
    if кусок:
        строки.append('    ' + ', '.join(кусок) + ',')
    строки.append('];')
    строки.append('')


строки = ['// Таблицы зиккурата из numpy (distributions/ziggurat_constants.h), 1-в-1.',
          '// Регенерация: `разработка/gen_ziggurat_tables.py`.',
          '',
          'pub const ZIGGURAT_NOR_R: f64 = %.17g;' % конст('ziggurat_nor_r'),
          'pub const ZIGGURAT_NOR_INV_R: f64 = %.17g;' % конст('ziggurat_nor_inv_r'),
          'pub const ZIGGURAT_EXP_R: f64 = %.17g;' % конст('ziggurat_exp_r'),
          '']

массив(строки, 'KI_DOUBLE', 'u64', ki, '0x%016X')
массив(строки, 'WI_DOUBLE', 'f64', wi, '%.17e')
массив(строки, 'FI_DOUBLE', 'f64', fi, '%.17e')
массив(строки, 'KE_DOUBLE', 'u64', ke, '0x%016X')
массив(строки, 'WE_DOUBLE', 'f64', we, '%.17e')

io.open(ВЫХОД, 'w', encoding='utf-8', newline='\n').write('\n'.join(строки))
print('→', ВЫХОД, '· ki[3]=%#x wi[3]=%.17e ke[3]=%#x we[3]=%.17e' % (ki[3], wi[3], ke[3], we[3]))
