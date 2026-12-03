# -*- coding: utf-8 -*-
"""A/B переноса хвоста мазка на листе 1400 px: HEAD против рабочего дерева, по N прогонов.

    python ab_tail.py            # 2 раунда
    python ab_tail.py 1          # прикидка

Рабочая версия = текущее дерево (`stroke_tail.rs` + `native.py` + verify/dump). База = те же
файлы из HEAD, при этом kistbox пересобирается под каждую версию (иначе база считает новым ядром).
"""

import os
# Временной каталог разработки: раньше здесь был жёстко прописан путь конкретной
# машины; теперь — система. (для воспроизведения замеров без личных путей)
import tempfile as _tf
_TEMP = os.path.join(_tf.gettempdir(), 'opencode')
import hashlib
import os
import shutil
import statistics
import subprocess
import sys
import time

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
РЕПО = os.path.dirname(ЗДЕСЬ)
PY = sys.executable
ИСТОЧНИК = os.path.join(ЗДЕСЬ, 'out', 'source',
                        '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')
ЭТАЛОН = 'ebc9bb5a8696c01caf32a85dba0d3f87'          # copy.png, 1400 px (кольцо 0.8)
# с --кольцо 0 — прежнее золото adbc5ff8f456f4cbea25d664efd84446
ПИ = os.path.join(ЗДЕСЬ, '..', 'движок')
ШИМ = os.path.join(ЗДЕСЬ, 'windll_patch')
ФАЙЛЫ = ['разработка/native.py', 'разработка/stroke_body.py',
         'разработка/kistbox/src/stroke_tail.rs', 'разработка/kistbox/src/prosvet.rs',
         'разработка/kistbox/src/razrownyat.rs', 'разработка/kistbox/src/cvet.rs',
         'разработка/kistbox/src/noise.rs', 'разработка/kistbox/src/rng.rs',
         'разработка/kistbox/src/lib.rs', 'разработка/verify_stroke_tail.py',
         'разработка/dump_stroke_tail.py']
РЕЗЕРВ = os.path.join(_TEMP, 'ab_tail_work')


def окружение():
    е = dict(os.environ)
    е['PYTHONPATH'] = os.pathsep.join([ПИ, ШИМ, е.get('PYTHONPATH', '')])
    е['PYTHONIOENCODING'] = 'utf-8'
    return е


def собрать():
    """Пересобрать kistbox под текущее содержимое исходников (молча, ошибки — наружу)."""
    r = subprocess.run(['cargo', 'build', '--release'], cwd=os.path.join(ЗДЕСЬ, 'kistbox'),
                       capture_output=True, text=True, env=окружение())
    if r.returncode != 0:
        print((r.stderr or '')[-1500:])
        raise SystemExit('сборка упала — режим не замерен')


def в_репо(ф):
    return os.path.join(РЕПО, ф.replace('/', os.sep))


def положить(режим):
    """'base' — файлы из HEAD (чего нет в HEAD — удаляем), 'new' — из резерва рабочего дерева.

    `prosvet.rs` и т. п. существуют только в рабочих файлах: если их не убрать на стороне базы,
    база поедает новым ядром и замер врёт в пользу правок.
    """
    for ф in ФАЙЛЫ:
        цель, копия = в_репо(ф), os.path.join(РЕЗЕРВ, os.path.basename(ф))
        if режим == 'new':
            if os.path.exists(копия):
                shutil.copyfile(копия, цель)
            elif os.path.exists(цель):
                os.remove(цель)
        else:
            р = subprocess.run(['git', 'show', 'HEAD:' + ф], cwd=РЕПО,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            if р.returncode == 0:
                open(цель, 'wb').write(р.stdout)
            elif os.path.exists(цель):
                os.remove(цель)


def прогон(каталог):
    т0 = time.perf_counter()
    subprocess.run([PY, '-X', 'utf8', 'paint_copy2.py', '--src', ИСТОЧНИК,
                    '--out', os.path.join(ЗДЕСЬ, 'out', каталог), '--side', '1400',
                    '--seed', '5', '--stages', '1234', '--fast', '--без-обзора'],
                   cwd=ЗДЕСЬ, env=окружение(), stdout=subprocess.DEVNULL,
                   stderr=subprocess.STDOUT, check=True)
    т = time.perf_counter() - т0
    мд5 = hashlib.md5(open(os.path.join(ЗДЕСЬ, 'out', каталог, 'copy.png'), 'rb').read()).hexdigest()
    return т, мд5


if __name__ == '__main__':
    раундов = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    os.makedirs(РЕЗЕРВ, exist_ok=True)
    for ф in ФАЙЛЫ:                                   # сохранить рабочее дерево (и стереть старое)
        ф_путь = os.path.join(РЕПО, ф.replace('/', os.sep))
        копия = os.path.join(РЕЗЕРВ, os.path.basename(ф))
        if os.path.exists(ф_путь):
            shutil.copyfile(ф_путь, копия)
        elif os.path.exists(копия):
            os.remove(копия)                          # файл удалён из дерева — не восстанавливать

    времена = {'base': [], 'new': []}
    хэш = {}
    try:
        for н in range(раундов):
            for режим in ('base', 'new'):
                положить(режим)
                собрать()
                т, мд5 = прогон('_tail_%s' % режим)
                времена[режим].append(т)
                хэш[режим] = мд5
                print('раунд %d · %-4s : %5.1f с · md5 %s %s'
                      % (н + 1, режим, т, мд5[:8], '' if мд5 == ЭТАЛОН else '≠ ЭТАЛОН'), flush=True)
    finally:
        for ф in ФАЙЛЫ:                               # вернуть рабочее дерево в любом случае
            цель = os.path.join(РЕПО, ф.replace('/', os.sep))
            копия = os.path.join(РЕЗЕРВ, os.path.basename(ф))
            if os.path.exists(копия):
                shutil.copyfile(копия, цель)
        собрать()

    б, н = statistics.median(времена['base']), statistics.median(времена['new'])
    print('\nмедиана база %5.1f с · правки %5.1f с · разница %+.1f с (%+.1f %%)'
          % (б, н, н - б, 100 * (н - б) / б))
    print('побитовость: база %s · правки %s · эталон %s'
          % (хэш['base'][:8], хэш['new'][:8], ЭТАЛОН[:8]))
