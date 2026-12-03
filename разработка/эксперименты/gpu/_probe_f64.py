# -*- coding: utf-8 -*-
"""Одиночный прогон GPU-конвейера _ровнять в-process: где вырастает f64."""
import sys, os
ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)
import importlib.util
spec = importlib.util.spec_from_file_location('ag', os.path.join(ЗДЕСЬ, 'g2_gpu_agent.py'))
ag = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ag)                      #nim, константы, shm — без сервера
import numpy as np
cp = ag.cp
У = ag.У

г = np.random.default_rng(7)
h, w = 380, 460
y, x = np.mgrid[0:h, 0:w]
V = 1.2 * np.exp(-(((x - w * 0.45) / (w * 0.30)) ** 2 + ((y - h * 0.5) / (h * 0.35)) ** 2))
V = (V + 0.02 * г.random((h, w))).astype(np.float32)
V[120:160, 200:260] = 0.05
цв = np.zeros((h, w, 3), np.float32)
цв[..., 0] = 0.30 + 0.1 * V
цв[..., 1] = 0.18
цв[..., 2] = 0.42 - 0.1 * V
Vg, цg = cp.asarray(V), cp.asarray(цв)
print('вход:', Vg.dtype, цg.dtype)

# по шагам как в укладка._ровнять
Ч = У.Ч
r = max(2, int(round(Ч._РОВНО * 34.0)))
n = max(2, int(round(Ч._РОВНО_ЩЕЛЬ * 34.0)))
своя = Vg > 0.69 * 0.55
print('своя:', своя.dtype)
есть = У._мениск(своя, 0.5 * n)
print('мениск:', есть.dtype)
V2 = Vg + (У._коробка(У._коробка(У._коробка((есть * 1.0).astype(cp.float32), r), r), r))
print('промежуточный:', V2.dtype)

V2, ушло = У._ровнять(Vg, цg, 34.0, 0.75, 0.55)
print('итог:', V2.dtype, None if ушло is None else ушло.dtype, 'цвет', цg.dtype)
