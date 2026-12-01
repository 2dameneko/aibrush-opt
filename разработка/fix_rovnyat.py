# -*- coding: utf-8 -*-
"""Чинит строки rovnyat.rs: убирает лишние ')' от неудачного regex, чистит read/write."""

import io

ПУТЬ = r'E:\Neural\aibrush-opt\разработка\kistbox\src\rovnyat.rs'
т = io.open(ПУТЬ, encoding='utf-8').read().split('\n')
выход = []
for л in т:
    # оставшийся хвост ');' вместо ';' в строках, где уже есть *ptr.add(...) =
    if ('*v2.add' in л or '*color.add' in л or '*ушло.add' in л) and л.rstrip().endswith(');') \
            and л.count('(') < л.count(')'):
        л = л.rstrip()[:-2] + ';'
    л = л.replace('*v2.add(i) = v2.read(i) * множитель);', '*v2.add(i) = *v2.add(i) * множитель;')
    л = л.replace('*v2.add(i) = v[i]);', '*v2.add(i) = v[i];')
    л = л.replace('*v2.add(i) = v[i] + (t[i] / вес[i] - v[i]) * есть_f[i] * доля);',
                  '*v2.add(i) = v[i] + (t[i] / вес[i] - v[i]) * есть_f[i] * доля;')
    л = л.replace('*v2.add(база) = uн[i]);', '*v2.add(база) = uн[i];')
    л = л.replace('*ушло.add(база) = u[i] - uн[i]);', '*ушло.add(база) = u[i] - uн[i];')
    л = л.replace('*color.add(база * 3 + j) = (своё * осталось + ц[j] * пришло) / ден);',
                  '*color.add(база * 3 + j) = (своё * осталось + ц[j] * пришло) / ден;')
    л = л.replace('*color.add(база * 3 + j) = rgb[j]);', '*color.add(база * 3 + j) = rgb[j];')
    выход.append(л)
io.open(ПУТЬ, 'w', encoding='utf-8', newline='\n').write('\n'.join(выход))
print('ок')
