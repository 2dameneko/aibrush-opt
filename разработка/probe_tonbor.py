# -*- coding: utf-8 -*-
"""Проверка снимка `тон_борозды`: shapes/strides/flags (почему access violation)."""

import os
import pickle

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(ЗДЕСЬ, 'out', 'tonbor_dump.pkl'), 'rb') as ф:
    Записи = pickle.load(ф)

for i, ((скр, проф, мас, вид, ved, недомес, ds), эталон) in enumerate(Записи[:5]):
    print('#%d скр%s c=%s · проф%s c=%s · мас%s c=%s · вид%s c=%s · ved%s c=%s · недомес=%.6g ds=%.6g → ответ %s'
          % (i, скр.shape, скр.flags['C_CONTIGUOUS'], проф.shape, проф.flags['C_CONTIGUOUS'],
             мас.shape, мас.flags['C_CONTIGUOUS'], вид.shape, вид.flags['C_CONTIGUOUS'],
             ved.shape, ved.flags['C_CONTIGUOUS'], недомес, ds,
             эталон.shape if эталон is not None else None))
