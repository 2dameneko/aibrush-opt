# -*- coding: utf-8 -*-
"""Пул сабпроцессов: превью до 4 параллельно и с приоритетом, листы строго по одному.

Рендер — только сабпроцессы существующего CLI (PLAN_APP.md §2): падение BLAS убивает джоб,
а не приложение, и лист побитово тот же, что из командной строки. Прогресс по полосам —
из stdout конвейера плюс счёт файлов `полоса_N.jsonl` в каталоге джоба (полоса заводится,
когда её_process стартует).
"""
import asyncio
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

import config
import схема


class Шина:
    """Шина событий для SSE (/events). Медленные читатели теряют события, а не процесс."""

    def __init__(self):
        self.подписчики = []

    def подписаться(self):
        q = asyncio.Queue(maxsize=256)
        self.подписчики.append(q)
        return q

    def отписаться(self, q):
        if q in self.подписчики:
            self.подписчики.remove(q)

    def публиковать(self, событие):
        for q in list(self.подписчики):
            try:
                q.put_nowait(событие)
            except asyncio.QueueFull:
                pass


class Воркер:
    def __init__(self, хранилище, шина):
        self.хр = хранилище
        self.шина = шина
        self.семаф_превью = asyncio.Semaphore(4)   # PLAN_APP.md §9: не более N превью
        self.семаф_листа = asyncio.Semaphore(1)    # лист берёт все ядра сам, он один
        self.превью_задачи = {}                    # ключ → asyncio.Task
        self.процессы = {}                         # ключ → Process (превью по ключу, листы по 'job_%d')
        self.отменено = set()                      # ключи, отменённые до/во время старта
        self.прогресс = {}                         # id джоба → {полос_всего, полос_готово, ...}
        self.гоню_очередь = False
        self.окружение = {}                        # версии интерпретаторов/библиотек/ядер

    # ------------------------------------------------------------- окружение рендера
    async def проверить_окружение(self):
        """Версии из RENDER_PY пишем в лог каждого джоба: результат привязан к окружению (§5)."""
        е = {'сервер': '%s %s' % (sys.version.split()[0], sys.executable),
             'движок_git': config.версия_движка(), 'kistbox_md5': config.отпечаток_ядер()}
        if config.ФАК_РЕНДЕР:
            е['рендер'] = 'заглушка (AIBRUSH_FAKE_RENDER)'
            self.окружение = е
            return е
        проба = ('import sys,numpy,scipy,PIL;'
                 'print(sys.version.split()[0]);'
                 'print(",".join([numpy.__version__, scipy.__version__, PIL.__version__]))')
        try:
            р = await asyncio.to_thread(
                subprocess.run, [config.RENDER_PY, '-X', 'utf8', '-c', проба],
                capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
            строки = (р.stdout or '').splitlines()
            е['рендер'] = '%s %s' % (строки[0] if строки else '?', config.RENDER_PY)
            if len(строки) > 1:
                н, с, п = строки[1].split(',')
                е['numpy'], е['scipy'], е['pillow'] = н, с, п
            if р.returncode != 0:
                е['рендер_ошибка'] = (р.stderr or '')[-400:]
        except (OSError, subprocess.TimeoutExpired, IndexError, ValueError) as в:
            е['рендер'] = 'НЕДОСТУПЕН: %s (%s)' % (config.RENDER_PY, в)
        self.окружение = е
        return е

    def _команда_прогона(self, argv):
        """argv = ['х', скрипт, ...]: в боевом режиме скрипт зовёт RENDER_PY, на тестах — заглушка."""
        if config.ФАК_РЕНДЕР:
            return [sys.executable, '-X', 'utf8', config.СТАБ] + argv[2:]
        return [config.RENDER_PY, '-X', 'utf8'] + argv[1:]

    async def _запустить(self, ключ, argv, е=None):
        """е — дополнительные переменные среды джоба (схема.окружение_джоба): None = обычная."""
        return await asyncio.create_subprocess_exec(
            *self._команда_прогона(argv),
            cwd=config.РАЗРАБОТКА, env=config.окружение_рендера(е),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)

    @staticmethod
    def _убить(процесс):
        """Снять всё дерево: paint_bands заводит детей, одного родителя мало."""
        try:
            subprocess.run(['taskkill', '/F', '/T', '/PID', str(процесс.pid)],
                           capture_output=True, timeout=15)
        except (OSError, subprocess.TimeoutExpired):
            try:
                процесс.kill()
            except ProcessLookupError:
                pass

    # ------------------------------------------------------------- превью
    async def превью(self, ключ, argv, файл, е=None):
        """Отрисовать тайл/шов-полосу в `файл`. Повторный вызов по тому же ключу ждёт текущий.

        е — дополнительные переменные среды из параметров (пульный черновик: KIST_SPAWN).
        """
        готовая = self.превью_задачи.get(ключ)
        if готовая:
            return готовая
        задача = asyncio.create_task(self._превью_прогон(ключ, argv, файл, е))
        self.превью_задачи[ключ] = задача
        return задача

    async def _превью_прогон(self, ключ, argv, файл, е=None):
        try:
            if ключ in self.отменено:
                return 'отменено'
            async with self.семаф_превью:
                if ключ in self.отменено:
                    return 'отменено'
                # конвейер пишет copy.png в --out: крутим его в отдельный временный каталог,
                # готовый PNG переезжает в кэш под именем ключа
                каталог = файл + '.tmp'
                os.makedirs(каталог, exist_ok=True)
                аргв = list(argv)
                аргв[аргв.index('--out') + 1] = каталог
                т0 = time.time()
                прог = await self._запустить(ключ, аргв, е)
                self.процессы[ключ] = прог
                хвост = await self._считать_вывод(прог, ключ)
                копия = os.path.join(каталог, 'copy.png')
                ок = прог.returncode == 0 and os.path.exists(копия)
                if ок:
                    os.replace(копия, файл)
                    self.хр.кэш_добавить(ключ, файл, os.path.getsize(файл))
                shutil.rmtree(каталог, ignore_errors=True)
                self.шина.публиковать({'тип': 'превью', 'ключ': ключ, 'ок': bool(ок),
                                       'сек': round(time.time() - т0, 1),
                                       'хвост': None if ок else хвост[-600:]})
                return 'готово' if ок else 'ошибка'
        finally:
            self.превью_задачи.pop(ключ, None)
            self.процессы.pop(ключ, None)
            self.отменено.discard(ключ)

    def превью_отменить(self, ключ):
        self.отменено.add(ключ)
        прог = self.процессы.get(ключ)
        if прог and прог.returncode is None:
            self._убить(прог)
            return 'снимаю'
        return 'снято'

    # ------------------------------------------------------------- лист из очереди
    async def запустить_очередь(self):
        if self.гоню_очередь:
            return 'уже гонится'
        self.гоню_очередь = True
        asyncio.create_task(self._гон())
        return 'гоним'

    async def _гон(self):
        try:
            for джоб in self.хр.джобы_в_очереди():
                if джоб['id'] in self.отменено:
                    continue
                await self._лист(джоб)
        finally:
            self.гоню_очередь = False

    async def лист_сейчас(self, джоб):
        """Одиночный лист вне пакетной «Работать» (для tests и ручного повтора)."""
        await self._лист(джоб)

    async def _лист(self, джоб):
        ид = джоб['id']
        ключ = 'job_%d' % ид
        if джоб['статус'] != 'queued' or ид in self.отменено:
            return
        async with self.семаф_листа:
            джоб = self.хр.джоб_получить(ид)
            if not джоб or джоб['статус'] != 'queued' or ид in self.отменено:
                self.отменено.discard(ид)
                return
            каталог = os.path.join(config.ЛИСТЫ, 'job_%d' % ид)
            os.makedirs(каталог, exist_ok=True)
            argv = json.loads(джоб['argv'])
            argv[argv.index('--out') + 1] = каталог
            with open(os.path.join(каталог, 'окружение.txt'), 'w', encoding='utf-8') as f:
                f.write(json.dumps(self.окружение, ensure_ascii=False, indent=1))
            self.хр.джоб_обновить(ид, статус='running', начат=time.time(), каталог=каталог,
                                  argv=json.dumps(argv))
            парам = json.loads(джоб['параметры'])
            # среда джоба: spawn-воркеры пульного черновика (KIST_SPAWN) приходят из параметров;
            # без пульных флагов словарь пуст — окружение побитово прежнее
            е = схема.окружение_джоба(парам)
            всего_полос = int(парам.get('полосы', 1))
            self.прогресс[ид] = {'полос_всего': всего_полос, 'полос_начато': 0,
                                 'полос_готово': 0, 'этап': None, 'сек': 0}
            т0 = time.time()
            монитор = asyncio.create_task(self._следить_за_полосами(ид, каталог))
            ошибка = None
            статус = 'done'
            try:
                прог = await self._запустить(ключ, argv, е)
                self.процессы[ключ] = прог
                хвост = await self._считать_вывод(прог, ключ, ловить=True, джоб=ид)
                if ид in self.отменено or прог.returncode not in (0, None):
                    статус = 'canceled' if ид in self.отменено else 'failed'
                if статус == 'failed':
                    ошибка = 'код %s\n%s' % (прог.returncode, хвост[-1200:])
                копия = os.path.join(каталог, 'copy.png')
                if статус == 'done' and not os.path.exists(копия):
                    статус, ошибка = 'failed', 'конвейер вышел без ошибки, но copy.png нет'
                if статус == 'done':
                    try:
                        метр = await self._метрики(каталог, джоб, argv)
                    except Exception as в:      # метрики — только приложение, не рендер:
                        метр = {'лист_метрики': 'сбой метрик: %r' % в}   # лист отбит быть не должен
                    self.хр.джоб_обновить(
                        ид, статус='done', длился=round(time.time() - т0, 1),
                        md5=hashlib.md5(open(копия, 'rb').read()).hexdigest(),
                        метрики=json.dumps(метр, ensure_ascii=False))
            finally:
                монитор.cancel()
                self.процессы.pop(ключ, None)
                self.отменено.discard(ид)
                if статус in ('failed', 'canceled'):
                    self.хр.джоб_обновить(ид, статус=статус,
                                          длился=round(time.time() - т0, 1), ошибка=ошибка)
                итог = {'тип': 'джоб', 'id': ид, 'статус': статус,
                        'сек': round(time.time() - т0, 1)}
                if статус == 'done':
                    д = self.хр.джоб_получить(ид)
                    итог['md5'] = д and д['md5']
                self.шина.публиковать(итог)

    async def _метрики(self, каталог, джоб, argv):
        """md5 обоих листов + SSIM/шов против источника (наш `лист_метрики.py`), без падений."""
        метр = {}
        for имя, кл in (('copy.png', 'md5'), ('copy_flat.png', 'md5_flat')):
            путь = os.path.join(каталог, имя)
            if os.path.exists(путь):
                метр[кл] = hashlib.md5(open(путь, 'rb').read()).hexdigest()
        if config.ФАК_РЕНДЕР:
            метр['примечание'] = 'заглушка рендера — метрик нет'
            return метр
        ист = self.хр.источник_получить(джоб['источник_id'])
        if not ист or not os.path.exists(ист['путь']):
            метр['примечание'] = 'источник удалён из списка — сравнение не считаем'
            with open(os.path.join(каталог, 'метрики.txt'), 'w', encoding='utf-8') as f:
                f.write(json.dumps(метр, ensure_ascii=False, indent=1))
            return метр
        парам = json.loads(джоб['параметры'])
        cmd = [config.RENDER_PY, '-X', 'utf8', 'лист_метрики.py', каталог,
               '--источник', ист['путь'], '--полосы', str(int(парам.get('полосы', 1))),
               '--ось', str(парам.get('ось', 'x'))]
        try:
            р = await asyncio.to_thread(
                subprocess.run, cmd, cwd=config.РАЗРАБОТКА, env=config.окружение_рендера(),
                capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=300)
            метр['лист_метрики'] = (р.stdout or '').strip()[-1200:]
            m = re.search(r'SSIM\s+([0-9.]+)', р.stdout or '')
            if m:
                метр['ssim'] = float(m.group(1))
        except (OSError, subprocess.TimeoutExpired) as в:
            метр['лист_метрики'] = 'не удалось: %s' % в
        with open(os.path.join(каталог, 'метрики.txt'), 'w', encoding='utf-8') as f:
            f.write(json.dumps(метр, ensure_ascii=False, indent=1))
        return метр

    async def _следить_за_полосами(self, ид, каталог):
        """Число заведённых `полоса_N.jsonl` = стартанувших процессов-полос."""
        было = 0
        while True:
            await asyncio.sleep(2)
            try:
                начато = len([ф for ф in os.listdir(каталог)
                              if ф.startswith('полоса_') and ф.endswith('.jsonl')])
            except OSError:
                return
            if начато != было:
                было = начато
                пр = self.прогресс.get(ид)
                if пр:
                    пр['полос_начато'] = начато
                    self.шина.публиковать({'тип': 'джоб', 'id': ид, 'статус': 'running',
                                           'полос_начато': начато,
                                           'полос_всего': пр['полос_всего']})

    # ------------------------------------------------------------- разбор stdout
    async def _считать_вывод(self, прог, ключ, ловить=False, джоб=None):
        """Читать stdout конвейера: хвост для отчёта + события прогресса (этапы, полосы)."""
        хвост = []
        этап_ре = re.compile(r'этап\s+(\d)\s+(\S+):\s*(\S*)\s*(\d+)\s*с')
        полоса_ре = re.compile(r'полоса\s+(\d+):\s*(\d+)\s*с')
        лист_ре = re.compile(r'лист\s+(\d+)x(\d+)\s+·\s+полос\s+(\d+)')

        async def поток():
            nonlocal хвост
            while True:
                с = await прог.stdout.readline()
                if not с:
                    break
                с = с.decode('utf-8', 'replace').rstrip()
                хвост.append(с)
                if len(хвост) > 60:
                    хвост.pop(0)
                if джоб is None:
                    continue
                пр = self.прогресс.get(джоб)
                m = лист_ре.search(с)
                if m and пр:
                    пр['полос_всего'] = int(m.group(3))
                m = этап_ре.search(с)
                if m and пр:
                    пр['этап'] = '%s %s' % (m.group(1), m.group(2))
                    self.шина.публиковать({'тип': 'джоб', 'id': джоб, 'статус': 'running',
                                           'этап': пр['этап']})
                m = полоса_ре.search(с)
                if m and пр:
                    пр['полос_готово'] = пр.get('полос_готово', 0) + 1
                    self.шина.публиковать({'тип': 'джоб', 'id': джоб, 'статус': 'running',
                                           'полос_готово': пр['полос_готово'],
                                           'полос_всего': пр['полос_всего']})
                if 'записан' in с and пр:
                    self.шина.публиковать({'тип': 'джоб', 'id': джоб, 'статус': 'сшивка'})

        await поток()
        await прог.wait()
        return '\n'.join(хвост)

    # ------------------------------------------------------------- отмена
    def отменить_джоб(self, ид):
        джоб = self.хр.джоб_получить(ид)
        if not джоб:
            return False
        if джоб['статус'] == 'running':
            self.отменено.add(ид)
            прог = self.процессы.get('job_%d' % ид)
            if прог and прог.returncode is None:
                self._убить(прог)
        elif джоб['статус'] == 'queued':
            self.отменено.add(ид)
            self.хр.джоб_обновить(ид, статус='canceled')
            self.шина.публиковать({'тип': 'джоб', 'id': ид, 'статус': 'canceled'})
        return True
