# -*- coding: utf-8 -*-
"""Пути, интерпретаторы, окружение приложения «Кистью».

Сервер живёт на постоянном `.venv` проекта; рисует ВСЕГДА отдельным интерпретатором
`RENDER_PY` — тем, на котором сняты эталонные md5 (см. историю коммитов). Нumpy/scipy/pillow
в `RENDER_PY` не обновлять: побитовость листа держится на порядке редукции OpenBLAS
из numpy 2.2.6. Версии обоих пишутся в лог каждого джоба.
"""
import hashlib
import os
import subprocess
import sys

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
ПРОЕКТ = os.path.dirname(ЗДЕСЬ)
РАЗРАБОТКА = os.path.join(ПРОЕКТ, 'разработка')   # dev-папка (не публикуется): исходники golden-тестов
ДВИЖОК = os.path.join(ПРОЕКТ, 'движок')           # движок + входные скрипты конвейера (cwd рендера)
ШИМ = os.path.join(ЗДЕСЬ, 'windll_patch')         # sitecustomize: mmap/warnings под Windows
ВЕБ = os.path.join(ЗДЕСЬ, 'web')

# Интерпретатор рендера. На нём сняты все эталонные md5; не обновлять библиотеки
# (побитовость листа держится на версии numpy/OpenBLAS). По умолчанию — постоянный
# `.venv` проекта: временный venv в %TEMP% чистильщик временных файлов подёрнул
# прямо во время ночного рендера (06.12, 03:15), а побитовость `.venv` подтверждена
# golden-тестом: numpy 2.2.6 / scipy 1.15.3 / pillow 12.3.0 дают ровно золотые md5.
# Своей дорогой — AIBRUSH_RENDER_PY; если `.venv` нет — серверный python (sys.executable).
_РЕНДЕР_ПРОЕКТ = os.path.join(ПРОЕКТ, '.venv', 'Scripts', 'python.exe')
RENDER_PY = os.environ.get('AIBRUSH_RENDER_PY') or (
    _РЕНДЕР_ПРОЕКТ if os.path.exists(_РЕНДЕР_ПРОЕКТ) else sys.executable)

# База рецептов с пресетами (ключ `пресеты_2800`). В репозитории — встроенная копия;
# своей можно задать AIBRUSH_RECIPE. Если файла нет — схема.ВСТРОЕННЫЕ_ПРЕСЕТЫ.
РЕЦЕПТ = os.environ.get('AIBRUSH_RECIPE') or os.path.join(ЗДЕСЬ, 'recipes', 'oil-bands-2800.json')

# Хранилище состояния: sqlite, загрузки, отмасштабированные исходники, кэш превью, листы.
ХРАНИЛИЩЕ = os.environ.get('AIBRUSH_DATA') or os.path.join(ЗДЕСЬ, 'data')
БД = os.path.join(ХРАНИЛИЩЕ, 'app.db')
ЗАГРУЗКИ = os.path.join(ХРАНИЛИЩЕ, 'uploads')
МИНИАТЮРЫ = os.path.join(ХРАНИЛИЩЕ, 'thumbs')
ОТСМ = os.path.join(ХРАНИЛИЩЕ, 'scaled')     # исходники, отмасштабированные до листа
КЭШ = os.path.join(ХРАНИЛИЩЕ, 'cache')       # PNG превью-тайлов и шов-полос
ЛИСТЫ = os.path.join(ХРАНИЛИЩЕ, 'out')       # каталоги готовых джобов
КРОПЫ = os.path.join(ХРАНИЛИЩЕ, 'crops')     # тайл-исходники для --src превью
КЭШ_ПОРОГ = 2 * 1024**3                       # LRU-потолок кэша превью, ~2 ГБ

ХОСТ = '127.0.0.1'
ПОРТ = int(os.environ.get('AIBRUSH_PORT', '8123'))

# Тестовый крючок: вместо конвейера гоняется заглушка (tests/stub_paint.py).
ФАК_РЕНДЕР = bool(os.environ.get('AIBRUSH_FAKE_RENDER'))
СТАБ = os.environ.get('STUB_PAINT') or os.path.join(ЗДЕСЬ, 'tests', 'stub_paint.py')

КИСТBOX_ДЛЛ = os.path.join(ПРОЕКТ, 'kistbox', 'target', 'release', 'kistbox.dll')


def окружение_рендера(доп=None):
    """Среду конвейера собираем как в `гейты.py`/`ab_tail.py`: движок + шим в PYTHONPATH.

    `доп` — дополнительные переменные джоба из рецепта (например KIST_SPAWN='1' для
    spawn-воркеров быстрого черновика). Без `доп` среда ровно прежняя.
    Память: пульный 2800 (--пул-кистей 8 + spawn) держит до ~6.8 ГБ резидентных воркеров —
    на машине с 64 ГБ ок, на меньшей убавляйте пул (предупреждение в слайдере и рецепте).
    """
    е = dict(os.environ)
    е['PYTHONPATH'] = os.pathsep.join([ДВИЖОК, ШИМ, е.get('PYTHONPATH', '')])
    е['PYTHONIOENCODING'] = 'utf-8'
    if доп:
        е.update({к: str(в) for к, в in доп.items()})
    return е


def версия_движка():
    """Короткий git-хэш репозитория — часть ключа кэша превью (движок только для чтения)."""
    try:
        r = subprocess.run(['git', '-C', ПРОЕКТ, 'rev-parse', '--short', 'HEAD'],
                           capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            return r.stdout.strip() or 'no-git'
    except (OSError, subprocess.TimeoutExpired):
        pass
    return 'no-git'


def отпечаток_ядер():
    """md5 Rust-ядра kistbox: лист зависит от него так же, как от numpy."""
    try:
        with open(КИСТBOX_ДЛЛ, 'rb') as f:
            return hashlib.md5(f.read()).hexdigest()[:12]
    except OSError:
        return 'нет-ядер'


def пути_в_порядке():
    for п in (ХРАНИЛИЩЕ, ЗАГРУЗКИ, МИНИАТЮРЫ, ОТСМ, КЭШ, ЛИСТЫ, КРОПЫ):
        os.makedirs(п, exist_ok=True)
