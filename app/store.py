# -*- coding: utf-8 -*-
"""Состояние приложения в SQLite: источники, очередь джобов, кэш превью (PLAN_APP.md §4, §9).

Одна машина, один пользователь — Redis/Postgres не нужны. Поток один (asyncio-цикл сервера),
но замок на месте: worker и фоновая чистка LRU лезут в ту же соединение-сессию.
"""
import json
import os
import sqlite3
import threading
import time

СХЕМА_БД = """
CREATE TABLE IF NOT EXISTS источник (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    создан REAL, путь TEXT, md5 TEXT, шир INTEGER, выс INTEGER,
    масштаб_в REAL, миниатюра TEXT
);
CREATE TABLE IF NOT EXISTS джоб (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    создан REAL, источник_id INTEGER, параметры TEXT,
    статус TEXT DEFAULT 'queued',           -- queued|running|done|failed|canceled
    команда TEXT, argv TEXT, каталог TEXT,
    начат REAL, длился REAL, оценка REAL,
    md5 TEXT, метрики TEXT, ошибка TEXT
);
CREATE TABLE IF NOT EXISTS превью (
    ключ TEXT PRIMARY KEY, файл TEXT, размер INTEGER,
    создан REAL, использован REAL
);
"""


class Хранилище:
    def __init__(self, путь_бд):
        os.makedirs(os.path.dirname(путь_бд), exist_ok=True)
        self.соед = sqlite3.connect(путь_бд, check_same_thread=False)
        self.соед.row_factory = sqlite3.Row
        self.замок = threading.RLock()
        with self.замок:
            self.соед.executescript(СХЕМА_БД)
            self.соед.commit()

    # ------------------------------------------------------------ источники
    def источник_добавить(self, путь, md5, шир, выс, миниатюра):
        with self.замок:
            к = self.соед.execute(
                'INSERT INTO источник (создан, путь, md5, шир, выс, миниатюра) '
                'VALUES (?,?,?,?,?,?)', (time.time(), путь, md5, шир, выс, миниатюра))
            self.соед.commit()
            return к.lastrowid

    def источник_получить(self, ид):
        р = self.соед.execute('SELECT * FROM источник WHERE id=?', (ид,)).fetchone()
        return dict(р) if р else None

    def источники(self):
        return [dict(р) for р in self.соед.execute(
            'SELECT * FROM источник ORDER BY id DESC')]

    # ------------------------------------------------------------ джобы
    def джоб_добавить(self, источник_id, параметры, оценка):
        with self.замок:
            к = self.соед.execute(
                'INSERT INTO джоб (создан, источник_id, параметры, оценка) VALUES (?,?,?,?)',
                (time.time(), источник_id, json.dumps(параметры, ensure_ascii=False), оценка))
            self.соед.commit()
            return к.lastrowid

    def джоб_обновить(self, ид, **поля):
        with self.замок:
            sets = ', '.join('%s=?' % к for к in поля)
            self.соед.execute('UPDATE джоб SET %s WHERE id=?' % sets,
                              (*поля.values(), ид))
            self.соед.commit()

    def джоб_получить(self, ид):
        р = self.соед.execute('SELECT * FROM джоб WHERE id=?', (ид,)).fetchone()
        return dict(р) if р else None

    def джобы(self):
        return [dict(р) for р in self.соед.execute('SELECT * FROM джоб ORDER BY id')]

    def джобы_в_очереди(self):
        return [dict(р) for р in self.соед.execute(
            "SELECT * FROM джоб WHERE статус='queued' ORDER BY id")]

    # ------------------------------------------------------------ кэш превью
    def кэш_найти(self, ключ):
        with self.замок:
            р = self.соед.execute('SELECT * FROM превью WHERE ключ=?', (ключ,)).fetchone()
            if not р:
                return None
            self.соед.execute('UPDATE превью SET использован=? WHERE ключ=?',
                              (time.time(), ключ))
            self.соед.commit()
            return dict(р)

    def кэш_добавить(self, ключ, файл, размер):
        with self.замок:
            self.соед.execute(
                'INSERT OR REPLACE INTO превью (ключ, файл, размер, создан, использован) '
                'VALUES (?,?,?,?,?)', (ключ, файл, размер, time.time(), time.time()))
            self.соед.commit()

    def кэш_почистить(self, порог):
        """LRU: суммарный размер превью не больше порога, старьё выбрасываем."""
        with self.замок:
            строки = self.соед.execute(
                'SELECT * FROM превью ORDER BY использован DESC').fetchall()
            всего, лишние = 0, []
            for р in строки:
                всего += р['размер'] or 0
                if всего > порог:
                    лишние.append(р)
            for р in лишние:
                try:
                    os.remove(р['файл'])
                except OSError:
                    pass
                self.соед.execute('DELETE FROM превью WHERE ключ=?', (р['ключ'],))
            self.соед.commit()
            return len(лишние)
