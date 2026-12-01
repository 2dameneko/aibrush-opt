# -*- coding: utf-8 -*-
"""Второй патч: подставить счётчики где_всего/ш_всего перед блоками тона/шва в rovnyat.rs."""

import io

ПУТЬ = r'E:\Neural\aibrush-opt\разработка\kistbox\src\rovnyat.rs'
т = io.open(ПУТЬ, encoding='utf-8').read()

# где_всего: число пикселей где == 1, в тональном блоке
метка_где = '        let mut где = vec![0u8; m];'
if 'let где_всего' not in т:
    т = т.replace(метка_где,
                  '        let mut где = vec![0u8; m];\n        let mut где_всего = 0usize;')
    т = т.replace('                где[i] = if есть_f[база] > 0.0 { 1 } else { 0 };',
                  '                где[i] = if есть_f[база] > 0.0 { 1 } else { 0 };\n'
                  '                if где[i] != 0 {\n                    где_всего += 1;\n                }')
    # объявляем до использования (после цикла)
    т = т.replace('.expect("есть не пуст");\n        let hc = y1 - y0;',
                  '.expect("есть не пуст");\n        let hc = y1 - y0;')

# ш_всего: число пикселей щели в шовном блоке пигмента
метка_ш = '            let mut в_с = vec![0f64; m2];'
if 'let ш_всего' not in т:
    т = т.replace(метка_ш,
                  '            let mut ш_всего = 0usize;\n            let mut в_с = vec![0f64; m2];')
    т = т.replace('                for y2 in 0..hc2 {', '                for y2 in 0..hc2 {')  # placeholder
    # считаем по ш

io.open(ПУТЬ, 'w', encoding='utf-8', newline='\n').write(т)
print('счётчики вставлены частично')
