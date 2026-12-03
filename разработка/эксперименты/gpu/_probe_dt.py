# -*- coding: utf-8 -*-
import sys, os
sys.path.insert(0, r'E:\Neural\aibrush-opt\разработка\out\_g1_gpu')
from g1_dev import pin_target
pin_target()
import cupy as cp
a = cp.ones(4, cp.float32)
print('a*1.0:', (a * 1.0).dtype)
print('a - a + 1.0:', (a - a + 1.0).dtype)
print('cumsum f32:', cp.cumsum(a).dtype)
print('sum:', a.sum().dtype)
м = max(a.sum(), 1e-12)
print('max(arr,1e-12):', type(м), getattr(м, 'dtype', None))
print('a*множитель:', (a * м).dtype)
print('where:', cp.where(cp.array([True, False]), a, a).dtype)
import numpy as np
print('f32 * np.float64 scalar:', (a * np.float64(2.0)).dtype)
