# -*- coding: utf-8 -*-
"""Побитовая сверка `plenka_f64` с движком на НАСТОЯЩИХ вызовах (`dump_plenka.py`).

    python verify_plenka.py

Каждый снятый вызов считается ТРИЖДЫ: оригинальным методом (с восстановленным состоянием
струй и краем), оригинальным методом с `край=None` и ядром в обеих ветках. Сравнение —
`np.array_equal(a.view(np.uint64), b.view(np.uint64))` по каждому полю ответа
(d, ц, край_в) и по `Струи.обмен`.
"""

import ctypes
import os
import sys

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
б = ctypes.CDLL(os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
б.plenka_f64.argtypes = [ctypes.c_void_p] * 15 + [ctypes.c_size_t] * 5 + \
                        [ctypes.c_void_p] * 4
б.plenka_f64.restype = ctypes.c_int

sys.path.insert(0, os.path.join(os.path.dirname(ЗДЕСЬ), 'движок'))
from кисть import срастание                                      # noqa: E402

родная = срастание.Струи.в_плёнку          # не подменённая: `native` сюда не подключался


class Край:
    """Подставка `Край`: кладёт/доля — сохранённые ответы живого вызова (методы чистые)."""

    def __init__(self, клада, дола):
        self.клада, self.дола = клада, дола

    def кладёт(self, i0, i1, f0, f1, г, ii, jj):
        return self.клада

    def доля(self, i0, i1, f0, f1, г, ii, jj):
        return self.дола


def у(a):
    return ctypes.c_void_p(a.ctypes.data) if a is not None else None


def равно(a, b):
    return a.shape == b.shape and np.array_equal(a.view(np.uint64), b.view(np.uint64))


def расхождение(a, b):
    return 0.0 if a.shape != b.shape else float(np.abs(a - b).max())


СНИМОК = os.path.join(ЗДЕСЬ, 'out', 'plenka_dump.npz')
if not os.path.exists(СНИМОК):     # снимок в git-игноре: на чистой копии гейт пропускаем, а не роняем
    print('нет %s — сначала `python dump_plenka.py`' % os.path.relpath(СНИМОК, ЗДЕСЬ))
    sys.exit(0)
данные = np.load(СНИМОК)
вызовов = плохо = 0
i = 0
while 'd_%d' % i in данные:
    d = np.ascontiguousarray(данные['d_%d' % i], np.float64)
    ц = np.ascontiguousarray(данные['ц_%d' % i], np.float64)
    i0 = np.ascontiguousarray(данные['i0_%d' % i], np.int64)
    i1 = np.ascontiguousarray(данные['i1_%d' % i], np.int64)
    f0п = np.ascontiguousarray(данные['f0_%d' % i], np.float64)   # (N, 1) — как в живом вызове
    f1п = np.ascontiguousarray(данные['f1_%d' % i], np.float64)
    f0, f1 = f0п.reshape(-1), f1п.reshape(-1)
    г = np.ascontiguousarray(данные['г_%d' % i], np.int64)
    ii = np.ascontiguousarray(данные['ii_%d' % i], np.int64)
    jj = np.ascontiguousarray(данные['jj_%d' % i], np.int64)
    L = np.ascontiguousarray(данные['L_%d' % i], np.float64)
    вс = np.ascontiguousarray(данные['всыром_%d' % i], np.float64)
    но = np.ascontiguousarray(данные['ношей_%d' % i], np.float64)
    кс = np.ascontiguousarray(данные['кс_%d' % i], np.float64)
    есть_край = bool(int(данные['край_%d' % i]))
    клада = np.ascontiguousarray(данные['клада_%d' % i], np.float64) if есть_край else None
    дола = np.ascontiguousarray(данные['дола_%d' % i], np.float64) if есть_край else None

    n0 = d.size
    n, nm = L.shape
    nc, nr = вс.shape
    ц_н = np.ascontiguousarray(срастание.из_кс(кс), np.float64)      # тот же вызов, что в оригинале

    def ядро(клада, дола):
        out_d = np.empty(n0, np.float64)
        out_ц = np.empty((n0, 3), np.float64)
        out_обм = np.empty(n0, np.float64)
        out_кр = np.empty(n0, np.float64) if дола is not None else None
        код = б.plenka_f64(у(d), у(ц), у(L), у(вс), у(но), у(ц_н),
                           у(i0), у(i1), у(f0), у(f1), у(г), у(ii), у(jj),
                           у(клада), у(дола),
                           n0, n, nc, nr, nm,
                           у(out_d), у(out_ц), у(out_обм), у(out_кр))
        return код, out_d, out_ц, out_обм, out_кр

    плохо_тут = []
    for вариант in ((('край',) if есть_край else ()) + ('None',)):
        край = Край(клада, дола) if вариант == 'край' else None
        сам = срастание.Струи.__new__(срастание.Струи)   # без __init__: только поле-атрибуты + методы
        сам.L, сам.в_сыром, сам.ношей, сам.кс, сам.обмен = L, вс, но, кс, None
        эт = родная(сам, d, ц, i0, i1, f0п, f1п, г, ii, jj, край)
        эт_d, эт_ц, эт_край, эт_крив = эт
        эт_обм = сам.обмен
        код, k_d, k_ц, k_обм, k_кр = ядро(клада if вариант == 'край' else None,
                                          дола if вариант == 'край' else None)
        вызовов += 1
        if код != 0:
            плохо_тут.append('%s: ядро отказ (код %d)' % (вариант, код))
        else:
            if not равно(k_d, эт_d):
                плохо_тут.append('%s: d, макс %.3e (%d/%d бит)'
                                 % (вариант, расхождение(k_d, эт_d),
                                    int((k_d.view(np.uint64) != эт_d.view(np.uint64)).sum()), n0))
            if not равно(k_ц, эт_ц):
                плохо_тут.append('%s: ц, макс %.3e (%d/%d бит)'
                                 % (вариант, расхождение(k_ц, эт_ц),
                                    int((k_ц.view(np.uint64) != эт_ц.view(np.uint64)).sum()), n0 * 3))
            if not равно(k_обм, эт_обм):
                плохо_тут.append('%s: обмен, макс %.3e' % (вариант, расхождение(k_обм, эт_обм)))
            ок_кр = (k_кр is None and not эт_крив) or \
                    (k_кр is not None and len(эт_крив) == 1 and равно(k_кр, эт_крив[0]))
            if not ок_кр:
                плохо_тут.append('%s: край_в не совпал' % вариант)
        if вариант == 'край':
            # эталон из прогона обязан совпасть со свежим пересчётом (иначе снимок/состояние поехали)
            if not (равно(эт_d, данные['dout_%d' % i]) and равно(эт_ц, данные['cout_%d' % i])
                    and равно(эт_обм, данные['обо_%d' % i])):
                плохо_тут.append('снимок не воспроизводится свежим оригиналом')
    if плохо_тут:
        плохо += 1
        if плохо <= 6:
            print('!! #%d n0=%d N=%d nc=%d nr=%d:' % (i, n0, n, nc, nr))
            for с in плохо_тут[:4]:
                print('   ', с)
    i += 1

print('\nв_плёнку — сверка с оригиналом:')
print('   сверено %d (вызовов снято %d × 2 ветки) · несовпало %d %s'
      % (вызовов, i, плохо, '✓' if плохо == 0 else '✗'))
sys.exit(1 if плохо else 0)
