# -*- coding: utf-8 -*-
"""Е-7 замеры: из чего состоит оверхед spawn-работника (для отчёта, не гейт)."""
import os
import pickle
import time

import numpy as np


def дитя_голый(труба):
    труба.send_bytes(b'ok')


def дитя_движок(труба):
    t0 = time.perf_counter()
    import numpy                                   # noqa: F401
    t1 = time.perf_counter()
    import кисть                                   # noqa: F401
    from кисть import Кисть                        # noqa: F401
    t2 = time.perf_counter()
    труба.send_bytes(b'%.2f %.2f' % (t1 - t0, t2 - t1))


def дитя_стенды(труба):
    from кисть import край, смешение
    t0 = time.perf_counter()
    край.заливка(0.6)
    t1 = time.perf_counter()
    смешение.заливка((0.5, 0.5, 0.5), 0.6)
    t2 = time.perf_counter()
    труба.send_bytes(('край=%.2f с смешение=%.2f с' % ((t1 - t0), (t2 - t1))).encode())


def дитя_attach(труба, описания):
    from кисть.ядра import _описание_из
    t0 = time.perf_counter()
    а = [_описание_из(о) for о in описания]
    t1 = time.perf_counter()
    труба.send_bytes(('attach %d отображений: %.3f с' % (len(а), t1 - t0)).encode())


if __name__ == '__main__':
    import multiprocessing as mp
    c = mp.get_context('spawn')

    t0 = time.perf_counter()
    a, b = c.Pipe()
    p = c.Process(target=дитя_голый, args=(b,), daemon=True); p.start(); b.close()
    a.recv_bytes()
    print('голый python-дитя (start→первый байт): %.2f с' % (time.perf_counter() - t0))

    t0 = time.perf_counter()
    a, b = c.Pipe()
    p = c.Process(target=дитя_движок, args=(b,), daemon=True); p.start(); b.close()
    данные = a.recv_bytes().decode()
    print('дитя с движком (numpy + кисть + kistbox): %.2f с всего (внутри: %s — счёты внутри,imports уже от `__main__`)'
          % (time.perf_counter() - t0, данные))

    t0 = time.perf_counter()
    a, b = c.Pipe()
    p = c.Process(target=дитя_стенды, args=(b,), daemon=True); p.start(); b.close()
    print('стенды в свежем процессе:', a.recv_bytes().decode(), '· всего %.2f с' % (time.perf_counter() - t0))

    # attach: сколько стоит открыть 150 именованных отображений (лист 1400 px: ~75 на рождение)
    import кисть.плитки as пл
    пл.ИМЕНОВАТЬ = True
    from кисть.ядра import _описание
    оп = [_описание(np.frombuffer(пл.общее_отображение(1 << 20), np.float32).reshape(256, 1024))
          for _ in range(150)]
    t0 = time.perf_counter()
    a, b = c.Pipe()
    p = c.Process(target=дитя_attach, args=(b, оп), daemon=True); p.start(); b.close()
    print(a.recv_bytes().decode(), '(без учёта импорта движка)')

    # пикль задачи: типичная кисть + запись мазка (то же платит и fork-путь, но на Windows это впервые)
    from кисть import Кисть
    ПРЕСЕТЫ = os.path.join(os.path.dirname(os.path.abspath(__import__('кисть').__file__)), '..', 'пресеты')
    import collections
    for имя, ш in (('круглая', 22), ('плоская', 46)):
        k = Кисть.из_файла(os.path.join(ПРЕСЕТЫ, имя + '.json'), ширина=ш)
        з = dict(точки=np.random.rand(60, 2), слой='основа', сид=1, ровно=None, нагрузка=0.3,
                 непрозрачность=1.0, краски=(np.array([0.5, 0.4, 0.3], np.float32),), раскладка='полосы',
                 разбавитель=None, запас=None, касание=None, полосы=None, по_гребням=None,
                 нагрузка_вдоль=None, волокна=None, нажим_руки=False, мешать_ниже=False)
        задача = (1, False, (0, 0, 100, 100), ('основа',), None, k, з, None)
        t0 = time.perf_counter()
        for _ in range(100):
            б = pickle.dumps(задача, pickle.HIGHEST_PROTOCOL)
        t1 = time.perf_counter()
        for _ in range(100):
            pickle.loads(б)
        t2 = time.perf_counter()
        print('%s: пикль задачи %d КБ · сборка %.2f мс/мазок · разбор %.2f мс/мазок'
              % (имя, len(б) // 1024, (t1 - t0) * 10, (t2 - t1) * 10))
