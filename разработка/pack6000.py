# -*- coding: utf-8 -*-
"""Кладёт входной лист рядом с результатом прогона и проверяет, что перенос полон.

Сверка по md5: копия входа в папке прогона — тот же файл, что рисовал движок.
"""

import os
# Временной каталог разработки: раньше здесь был жёстко прописан путь конкретной
# машины; теперь — система. (для воспроизведения замеров без личных путей)
import tempfile as _tf
_TEMP = os.path.join(_tf.gettempdir(), 'opencode')
import hashlib
import os
import shutil

ИСХОДНИК = (r'E:\Neural\aibrush-opt\разработка\out\source\\'
            '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')
ПАПКА = r'E:\Neural\photocraft\work\aibrush-test\full_733_6000'
ЦЕЛЬ = os.path.join(ПАПКА, 'source.png')

if not os.path.exists(ЦЕЛЬ):
    shutil.copy2(ИСХОДНИК, ЦЕЛЬ)
    print('вход скопирован →', ЦЕЛЬ)


def md5(путь, блок=1 << 20):
    h = hashlib.md5()
    with open(путь, 'rb') as ф:
        while True:
            чанк = ф.read(блок)
            if not чанк:
                break
            h.update(чанк)
    return h.hexdigest()


print('md5 входа:', md5(ИСХОДНИК), '·', md5(ЦЕЛЬ),
      '· совпало:', md5(ИСХОДНИК) == md5(ЦЕЛЬ))

print()
print('содержимое %s:' % ПАПКА)
всего = 0
for корень, _, файлы in os.walk(ПАПКА):
    for имя in sorted(файлы):
        путь = os.path.join(корень, имя)
        размер = os.path.getsize(путь) / 1048576.0
        всего += размер
        print('  %-46s %8.1f МБ' % (путь.replace(ПАПКА + os.sep, ''), размер))
print('  %-46s %8.1f МБ' % ('ИТОГО', всего))

остаток = os.path.join(_TEMP, 'bench-fork\\full6000')
print()
print('в Temp осталось:', sorted(os.listdir(остаток)) if os.path.isdir(остаток) else 'папки нет')
