# -*- coding: utf-8 -*-
"""Сверка листа, прогнанного движком, с листом того же движка с Rust-ядром цикла контактов.

Интеграция в движок (`укладка._шаг_мазка`) проверяется только так: снимок мазка проверяет ядро,
а здесь проверяется ещё и обвязка — что движок ПЕРЕВЯЗЫВАЕТ правильные имена и ничего не ждёт
после цикла. PNG сравниваем побитово.

    python cmp_runs.py out/py400 out/rs400
"""
import glob
import hashlib
import io
import os
import sys

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))


def лист(каталог):
    """png листа → sha256 (побитово)"""
    файлы = sorted(glob.glob(os.path.join(каталог, '*.png')))
    if not файлы:
        raise SystemExit('нет png в %s' % каталог)
    х = hashlib.sha256()
    for путь in файлы:
        with open(путь, 'rb') as f:
            х.update(io.open(путь, 'rb').read())
    return {os.path.basename(путь): hashlib.sha256(open(путь, 'rb').read()).hexdigest()
            for путь in файлы}, х.hexdigest()


def main():
    а, б = sys.argv[1], sys.argv[2]
    fa, ha = лист(а)
    fb, hb = лист(б)
    for имя in sorted(set(fa) | set(fb)):
        print('%-28s %s' % (имя, 'одинаково' if fa.get(имя) == fb.get(имя)
                            else 'РАЗЛИЧАЕТСЯ' if имя in fa and имя in fb else 'нет файла'))
    print('лист %s: %s' % (а, 'побитово совпадает ✓' if ha == hb else 'РАСХОДИТСЯ ✗'))
    return 0 if ha == hb else 1


if __name__ == '__main__':
    raise SystemExit(main())
