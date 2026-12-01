# -*- coding: utf-8 -*-
"""Вставляет блок обёрток масок в native.py (кириллица в консоли Windows ломается)."""

import io

ПУТЬ = r'E:\Neural\aibrush-opt\разработка\native.py'
МЕТКА = '# --------------------------------------------------------------- ноша (срастание)'

БЛОК = r'''
# --------------------------------------------------------------- маски плёнки
_MASK_DT = np.uint8


def _как_u8(a):
    """bool/uint8-маска в C-непрерывный uint8 (побитово те же 0/1)."""
    if a.dtype == np.bool_:
        return np.ascontiguousarray(a.view(np.uint8))
    if a.dtype == np.uint8:
        return np.ascontiguousarray(a)
    return np.ascontiguousarray(a.astype(np.uint8))


def _рамка(a, поле, родная):
    if a.dtype != np.bool_ or a.ndim != 2:
        return родная(a, поле)
    a8 = _как_u8(a)
    буф = np.empty(4, np.int64)
    код = б.frame_u8(_у(a8), a.shape[0], a.shape[1], int(поле), _у(буф))
    if not код:
        return None
    y0, y1, x0, x1 = (int(v) for v in буф)
    return (slice(max(y0, 0), min(y1, a.shape[0])),
            slice(max(x0, 0), min(x1, a.shape[1])))


def _круг(a, R, родная):
    if a.dtype != np.bool_ or a.ndim != 2:
        return родная(a, R)
    a8 = _как_u8(a)
    out = np.empty(a.shape, _MASK_DT)
    б.circle_u8(_у(a8), a.shape[0], a.shape[1], float(R), _у(out))
    return out.view(np.bool_)


def _мениск(плёнка, R, родная):
    if плёнка.dtype != np.bool_ or плёнка.ndim != 2:
        return родная(плёнка, R)
    п8 = _как_u8(плёнка)
    out = np.empty(плёнка.shape, _MASK_DT)
    б.meniscus_u8(_у(п8), плёнка.shape[0], плёнка.shape[1], float(R), _у(out))
    return out.view(np.bool_)


def _дыры(плёнка, R, родная):
    if плёнка.dtype != np.bool_ or плёнка.ndim != 2:
        return родная(плёнка, R)
    п8 = _как_u8(плёнка)
    out = np.empty(плёнка.shape, _MASK_DT)
    код = б.holes_u8(_у(п8), плёнка.shape[0], плёнка.shape[1], float(R), _у(out))
    if not код:
        return None
    return out.view(np.bool_)


def _разлить(зерно, где, проходов, родная):
    if (зерно.dtype != np.bool_ or где.dtype != np.bool_
            or зерно.shape != где.shape or зерно.ndim != 2):
        return родная(зерно, где, проходов)
    з8, г8 = _как_u8(зерно), _как_u8(где)
    out = np.empty(зерно.shape, _MASK_DT)
    б.flood_u8(_у(з8), _у(г8), зерно.shape[0], зерно.shape[1], int(проходов), _у(out))
    return out.view(np.bool_)


def _шов(своя, чужая, след_св, след_ч, W, родная):
    if (своя.dtype != np.bool_ or чужая.dtype != np.bool_
            or след_св.dtype != np.bool_ or след_ч.dtype != np.bool_
            or своя.shape != чужая.shape or след_св.shape != своя.shape
            or след_ч.shape != своя.shape):
        return родная(своя, чужая, след_св, след_ч, W)
    с8, ч8 = _как_u8(своя), _как_u8(чужая)
    сс8, сч8 = _как_u8(след_св), _как_u8(след_ч)
    out = np.empty(своя.shape, _MASK_DT)
    код = б.seam_u8(_у(с8), _у(ч8), _у(сс8), _у(сч8),
                    своя.shape[0], своя.shape[1], float(W), _у(out))
    if not код:
        return None
    return out.view(np.bool_)

'''

т = io.open(ПУТЬ, encoding='utf-8').read()
if '_как_u8' in т:
    print('уже вставлено')
    raise SystemExit(0)
if МЕТКА not in т:
    raise SystemExit('нет метки: ' + МЕТКА)
т = т.replace(МЕТКА, БЛОК + МЕТКА, 1)
io.open(ПУТЬ, 'w', encoding='utf-8', newline='').write(т)
print('вставлено', len(БЛОК), 'символов')
