# -*- coding: utf-8 -*-
"""B1b (5090): держать H2D-стрим ~40 с, чтобы снять Gen/ширину линка под нагрузкой."""
import sys, time
import torch
sys.path.insert(0, r"E:\Neural\aibrush-opt\разработка\out\_g1_gpu")
from g1_5090 import select

i = select()
n = 200 * 2**20 // 4
src = torch.empty(n, dtype=torch.float32, pin_memory=True)
dst = torch.empty(n, dtype=torch.float32, device=f"cuda:{i}")
t0 = time.perf_counter()
while time.perf_counter() - t0 < 40:
    dst.copy_(src)
torch.cuda.synchronize()
