# -*- coding: utf-8 -*-
"""Сколько карточка пресета стоит в боёвке СЕЙЧАС: прогоны командой самого приложения.

Нужно для честных карточек (`app/recipes/*.json`, `время_с`): это база оценок времени в
приложении, поэтому мерить надо РОВНО той командой и средой, которые приложение отдаёт
пользователю (`схема.команда` + `схема.окружение_джоба`), а не похожим ручным рецептом.

    python -X utf8 ab_карточка.py b085_p20                 # 2 повтора
    python -X utf8 ab_карточка.py fast_draft_2800_f32 3 --side 2800

Вывод: wall каждого прогона, md5 листа, минимум и медиана. Минимум — то, что кладём в
карточку (оценка «сколько ждать» не должна обещать лишнего на чистом вечере).
"""
import hashlib
import json
import os
import subprocess
import sys
import time

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))          # `разработка`
КОРЕНЬ = os.path.dirname(ЗДЕСЬ)
АРТ = os.path.join(ЗДЕСЬ, 'out', '_coord')
sys.path.insert(0, os.path.join(КОРЕНЬ, 'app'))

import config                                               # noqa: E402
import схема                                                # noqa: E402

СНИМАТЬ = ('KIST_ПРИБЛ', 'KIST_ПРИБЛ_МИНУС', 'KIST_GPU', 'KIST_ROVNO', 'KIST_SPLAT_RUN',
           'KIST_BATCH', 'KIST_NATIVE', 'KIST_NATIVE_STRICT', 'KIST_SPAWN', 'KIST_BOX',
           'KIST_KS', 'KIST_А3', 'KIST_RUN', 'KIST_RUN_ЯДРО')


def карта(ключ):
    пр = схема.пресеты()
    if ключ not in пр:
        raise SystemExit('нет карточки %r; есть: %s' % (ключ, sorted(пр)))
    return пр[ключ]


def прогон(метка, ключ, н, side, seed=None, парам_доп=None):
    пр = карта(ключ)
    парам = dict(схема.по_умолчанию())
    парам.update({к: в for к, в in пр.items() if к not in ('смысл', 'ssim_к_источнику',
                                                            'память_гб', 'время_с')})
    парам['side'] = side
    if парам_доп:
        парам.update(парам_доп)
    if seed is not None:
        парам['seed'] = seed
    src = os.path.join(ЗДЕСЬ, 'out', 'source',
                       '_paint___lt_shad_40_dp_blu_60_2026-11-27-205608__0-2-2-5.png')
    out = os.path.join(АРТ, 'card_%s_%d' % (метка, н))
    env = {к: в for к, в in config.окружение_рендера(схема.окружение_джоба(парам)).items()
           if к not in СНИМАТЬ}
    env.update(схема.окружение_джоба(парам))                # их не снимаем
    argv = схема.команда(парам, src, out)
    cmd = [config.RENDER_PY, '-X', 'utf8'] + argv
    лог = os.path.join(АРТ, 'card_%s_%d.log' % (метка, н))
    т0 = time.perf_counter()
    with open(лог, 'w', encoding='utf-8', errors='replace') as ф:
        p = subprocess.run(cmd, cwd=config.РАЗРАБОТКА, stdout=ф, stderr=subprocess.STDOUT,
                           env=env, timeout=1200)
    wall = time.perf_counter() - т0
    лист = os.path.join(АРТ, out if os.path.isabs(out) else 'card_%s_%d' % (метка, н),
                        'copy.png')
    md5 = hashlib.md5(open(лист, 'rb').read()).hexdigest() if os.path.exists(лист) else ''
    print('%-26s #%d wall=%6.1f rc=%d copy=%s'
          % (метка, н, wall, p.returncode,
             md5[:8]),
          flush=True)
    print('   команда: %s' % ' '.join(argv[:2] + argv[3:]), flush=True)
    return wall, md5


def мин_и_медиана(стены):
    return min(стены), sorted(стены)[len(стены) // 2]


if __name__ == '__main__':
    арг, і, парам_доп = [], 1, {}
    while і < len(sys.argv):
        if sys.argv[і] == '--парам':
            і += 1
            while і < len(sys.argv) and not sys.argv[і].startswith('--'):
                к, в = sys.argv[і].split('=', 1)
                парам_доп[к] = в
                і += 1
            continue
        арг.append(sys.argv[і])
        і += 1
    ключ = арг[0]
    повторов = int(арг[1]) if len(арг) > 1 else 2
    side = int(арг[2]) if len(арг) > 2 else 2800
    seed = int(арг[3]) if len(арг) > 3 else None
    эт = os.environ.get('ОЖИДАЕМЫЙ_MD5', '')
    print('карточка %s: время_с сейчас %s · источник %s'
          % (ключ, карта(ключ).get('время_с'), os.environ.get('ОЖИДАЕМЫЙ_MD5') or '—'))
    if парам_доп:
        # парное чередование: карточка как есть, карточка с параметром, и ещё раз то и другое
        базы, опыты = [], []
        for н in range(1, повторов + 1):
            с, md5 = прогон(ключ + '_def', ключ, н, side, seed)
            базы.append(с)
            с2, md52 = прогон(ключ + '_доп', ключ, н, side, seed,
                             парам_доп=парам_доп)
            опыты.append(с2)
            if эт:
                print('   листы: база %s, опыт %s (эталон %s)'
                      % ('=' if md5.startswith(эт) else '≠',
                         '=' if md52.startswith(эт) else '≠', эт), flush=True)
            if md5 != md52:
                print('   ЛИСТЫ РАЗНЫЕ (%s против %s) — мера не побитовая'
                      % (md5[:8], md52[:8]), flush=True)
        бм, бд = мин_и_медиана(базы)
        ом, од = мин_и_медиана(опыты)
        print('%s %s: база мин %.1f · опыт мин %.1f → %+.1f %% (мин) · %+.1f %% (медиана)'
              % (ключ, парам_доп, бм, ом, 100.0 * (ом / бм - 1), 100.0 * (од / бд - 1)))
        записи = [dict(карточка=ключ, side=side, парам_доп=парам_доп, база=базы, опыт=опыты,
                       дельта_мин=round(100.0 * (ом / бм - 1), 2),
                       было=карта(ключ).get('время_с'))]
    else:
        стены = []
        for н in range(1, повторов + 1):
            с, md5 = прогон(ключ, ключ, н, side, seed)
            if эт:
                print('   лист %s (эталон %s)'
                      % ('= эталон' if md5.startswith(эт) else '≠ ЭТАЛОН', эт), flush=True)
            стены.append(с)
        м, д = мин_и_медиана(стены)
        print('%s: мин %.1f с · медиана %.1f с · все %s'
              % (ключ, м, д, ' '.join('%.1f' % с for с in стены)))
        записи = [dict(карточка=ключ, side=side, стены=[round(с, 1) for с in стены],
                       мин=round(м, 1), было=карта(ключ).get('время_с'))]
    with open(os.path.join(АРТ, 'карточки_замеры.jsonl'), 'a', encoding='utf-8') as ф:
        for з in записи:
            ф.write(json.dumps(з, ensure_ascii=False) + '\n')
