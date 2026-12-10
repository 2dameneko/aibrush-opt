# -*- coding: utf-8 -*-
"""Процессы для измерителей «знать до кладки» на любой платформе.

POSIX: `fork` — потомки видят подложки и таблицы родителя по памяти.
Windows: `fork` нет (только `spawn`); потомкам память НЕ видна, поэтому:
  * `предел._разом` — считается в НИТЯХ (`ThreadPoolExecutor`): подложки в общей памяти, каждая
    задача берёт свою копию (`pickle.loads` создаёт свой холст), сами нити глобальные словари
    только читают — гонок нет;
  * `ряды/фактура/калибровка.пересчитать` — `spawn` с пулом процессов (задачи — tuple из
    чисел и строк, функции модульные, pickle им под силу).

Класс `НетОбщейПамяти` — для инструментов, которым память родителя нужна безусловно (варианты).
"""
import multiprocessing as mp
import os

_ЕСТЬ_FORK = 'fork' in mp.get_all_start_methods()


def есть_fork():
    return _ЕСТЬ_FORK


def среда():
    """Контекст процессов: fork, если есть (POSIX); иначе spawn (Windows). Родитель — не демон."""
    if _ЕСТЬ_FORK and not mp.current_process().daemon:
        return mp.get_context('fork')
    return mp.get_context('spawn')


def пул(процессов):
    """Пул процессов нужной ширины (потолок 16)."""
    n = max(1, min(16, int(процессов)))
    return среда().Pool(n)


def разом(ф, зз, процессов=None, chunksize=1, потоки=False):
    """ф по заданиям в параллели: fork (POSIX) — процессы; Windows — нити (`потоки=True`) или
    последовательно. Порядок ответов — как у заданий."""
    зз = list(зз)
    if not зз:
        return []
    if процессов is None:
        процессов = min(16, os.cpu_count() or 1, len(зз))
    n = max(1, int(процессов))
    if n <= 1:
        return [ф(з) for з in зз]
    if _ЕСТЬ_FORK:
        with пул(n) as п:
            return п.map(ф, зз, chunksize=chunksize)
    if потоки:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(n) as п:
            return list(п.map(ф, зз))
    return [ф(з) for з in зз]
