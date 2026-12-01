# Замер стоимости самого ЗАПУСКА процесса-полосы (spawn-ребёнок) — без покраски.
# 1) сколько стоит import цепочки paint_copy2+движок (это делает каждый spawn-ребёнок
#    при реимпорте __mp_main__/paint_bands) + включить_нативные();
# 2) wall-time Pool(N).map(noop) — чистый bootstrap spawn с реимпортом этого модуля.
import multiprocessing as mp
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def noop(x):
    return (os.getpid(), x)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    т0 = time.perf_counter()
    import numpy  # noqa: F401
    t_np = time.perf_counter() - т0
    т0 = time.perf_counter()
    import paint_copy2 as pc
    t_pc = time.perf_counter() - т0
    т0 = time.perf_counter()
    ок = pc.включить_нативные()
    t_nat = time.perf_counter() - т0
    print(f'import numpy: {t_np:.2f} с · import paint_copy2(движок): {t_pc:.2f} с · '
          f'включить_нативные: {t_nat:.2f} с ({ок})')
    ctx = mp.get_context('spawn')
    for k in (n,):
        т0 = time.perf_counter()
        with ctx.Pool(k) as pool:
            got = pool.map(noop, range(k))
        t_all = time.perf_counter() - т0
        print(f'spawn Pool({k}).map(noop) с реимпортом модуля: {t_all:.2f} с '
              f'({t_all / k:.2f} с/процесс, включая пайп/старт python)')
