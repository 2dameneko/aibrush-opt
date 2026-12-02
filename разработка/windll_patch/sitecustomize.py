"""Windows-совместимость для движков aibrush / aibrushmanga.

В CPython на Windows у mmap.mmap нет ни флагов MAP_SHARED/MAP_PRIVATE (они только на
Unix), ни самого keyword-аргумента `flags`, а движок передаёт их всегда. Память всё
равно одна в пределах процесса, поэтому холст заводим с ядра=1 (общая память между
процессами на Windows через такой mmap не работает).
"""
import mmap
import os
import sys
import warnings

if not hasattr(mmap, 'MAP_SHARED'):
    mmap.MAP_SHARED = 0
    mmap.MAP_PRIVATE = 0

if os.name == 'nt' and getattr(mmap.mmap, '_win_shim', False) is False:
    _мок = mmap.mmap

    def _mmap_windows(fileno, length, tagname=None, access=None, offset=0, *a, **kw):
        kw.pop('flags', None)
        kw.pop('prot', None)
        kw.pop('inheritable', None)
        if a:
            kw.setdefault('flags', a[0])
        if access is None:
            return _мок(fileno, length, tagname, offset=offset, **kw) if tagname else _мок(fileno, length, **kw)
        return _мок(fileno, length, tagname, access, offset, **kw)

    _mmap_windows._win_shim = True
    _mmap_windows.__doc__ = _мок.__doc__
    mmap.mmap = _mmap_windows

# warnings.warn(..., skip_file_prefixes=) появился только в 3.12
_orig_warn = warnings.warn


def _warn(message, category=UserWarning, stacklevel=1, source=None, **kw):
    kw.pop('skip_file_prefixes', None)
    return _orig_warn(message, category, stacklevel, source)


if not hasattr(warnings.warn, '_win_shim'):
    _warn._win_shim = True
    warnings.warn = _warn

# П7: на Windows `multiprocessing.connection.wait` зовёт `sys.getwindowsversion()` для каждой готовой
# трубы при каждом ожидании (в 3.10 это ещё и незакешированный запрос к ОС: ~26 мкс/вызов). Версия Windows
# за жизнь процесса не меняется, а на очереди мазков spawn-процессов это десятки тысяч вызовов: лист 1400 px
# терял ~4 с (профиль П6: 83 268 вызова, 4.27 с). Версию кешируем на весь процесс.
if os.name == 'nt':
    try:
        _winver = sys.getwindowsversion()
        sys.getwindowsversion = lambda *а, **к: _winver
    except Exception:                                   # noqa: BLE001 — не получилось: как было
        pass
