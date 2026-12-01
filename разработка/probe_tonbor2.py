# -*- coding: utf-8 -*-
"""Диагностика `тон_борозды`: ved — на какой размер, что за скр."""

import os
import pickle

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(ЗДЕСЬ, 'out', 'tonbor_dump.pkl'), 'rb') as ф:
    Записи = pickle.load(ф)

for i, ((скр, проф, мас, вид, ved, недомес, ds), эталон) in enumerate(Записи[:3]):
    print('#%d скр=%s · ved=%s · ved min/max=%d/%d · проф=%s' %
          (i, скр.shape, ved.shape, int(ved.min()), int(ved.max()), проф.shape))