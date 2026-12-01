# -*- coding: utf-8 -*-
"""Порядок сложения в matmul numpy для наших малых матриц: (n,3)@(3,12) и (n,12)@(12,3).

Если это простой порядок (по k слева направо, или справа налево, или попарно) — его можно
повторить в Rust побитово и унести `в_кс`/`из_кс` целиком.
"""

import numpy as np

г = np.random.default_rng(0)


def порядок(а, б, вариант):
    """а (n,k) @ б (k,m) — своими руками, с разным порядком суммирования по k."""
    n, k = а.shape
    m = б.shape[1]
    out = np.zeros((n, m))
    if вариант == 'слева':
        for j in range(m):
            for i in range(n):
                s = 0.0
                for q in range(k):
                    s += а[i, q] * б[q, j]
                out[i, j] = s
    elif вариант == 'справа':
        for j in range(m):
            for i in range(n):
                s = 0.0
                for q in range(k - 1, -1, -1):
                    s += а[i, q] * б[q, j]
                out[i, j] = s
    elif вариант == 'попарно_слева':
        # pairwise: сложить сначала первую половину, потом вторую
        for j in range(m):
            for i in range(n):
                п = [а[i, q] * б[q, j] for q in range(k)]
                while len(п) > 1:
                    новые = []
                    for q in range(0, len(п) - 1, 2):
                        новые.append(п[q] + п[q + 1])
                    if len(п) % 2:
                        новые.append(п[-1])
                    п = новые
                out[i, j] = п[0]
    elif вариант == 'попарно_справа':
        for j in range(m):
            for i in range(n):
                п = [а[i, q] * б[q, j] for q in range(k)]
                while len(п) > 1:
                    новые = []
                    for q in range(len(п) - 1, 0, -2):
                        новые.append(п[q] + п[q - 1])
                    if len(п) % 2:
                        новые.append(п[0])
                    новые.reverse()
                    п = новые
                out[i, j] = п[0]
    return out


for (k, m, имя) in ((3, 12, '(n,3)@(3,12) — в_кс'), (12, 3, '(n,12)@(12,3) — из_кс'),
                    (12, 24, '(n,12)@(12,24)')):
    n = 300
    а = г.uniform(-1, 1, (n, k)) * 5.0
    б = г.uniform(-1, 1, (k, m)) * 3.0
    нп = а @ б
    print('=== %s ===' % имя)
    for вариант in ('слева', 'справа', 'попарно_слева', 'попарно_справа'):
        наш = порядок(а, б, вариант)
        ок = np.array_equal(нп.view(np.uint64), наш.view(np.uint64))
        d = int((нп.view(np.uint64) != наш.view(np.uint64)).sum())
        print('   %-18s %s (%d из %d)' % (вариант, '✓' if ок else '✗', d, нп.size))
    print()
