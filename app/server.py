# -*- coding: utf-8 -*-
"""Сервер приложения «Кистью»: FastAPI на 127.0.0.1, статика и API из одного процесса.

Эндпоинты — по PLAN_APP.md §6. Сервер НИЧЕГО не рисует сам: только готовит кропы, собирает
команду (`схема.команда`) и отдаёт её воркеру. Никаких правок движка.
"""
import asyncio
import hashlib
import json
import os
import re
import threading
import time

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

import config
import схема
import worker
from store import Хранилище

app = FastAPI(title='Кистью', docs_url='/api')
ДОПУСТИМЫЕ_ФАЙЛЫ = {'copy.png', 'copy_flat.png', 'обзор.png', 'палитра.png',
                   'метрики.txt', 'окружение.txt', 'полосы.json'}
ШИРИНА_ШВА = 512        # высота шов-полосы, px: ≥ 4 ширин самой крупной кисти (130 px)


# ---------------------------------------------------------------------_image helpers
def md5_файла(путь):
    h = hashlib.md5()
    with open(путь, 'rb') as f:
        for блок in iter(lambda: f.read(1 << 20), b''):
            h.update(блок)
    return h.hexdigest()


def подготовить_источник(путь):
    """md5 + размеры + миниатюра. PIL за нас: uint16 → //257, первые 3 канала."""
    from PIL import Image
    md5 = md5_файла(путь)
    with Image.open(путь) as им:
        ш, в = им.size
        мин = им.copy()
        мин.thumbnail((256, 256))
        имя = 'src_%s_%s.jpg' % (md5[:10], time.strftime('%H%M%S'))
        мин.convert('RGB').save(os.path.join(config.МИНИАТЮРЫ, имя), quality=82)
    return md5, ш, в, имя


def сохранить_атомично(им, цель, **kwargs):
    """Сохранить картинку через временный файл и переименовать его.

    Временное имя — с pid и номером потока: при быстром драге окна два потока кроят один и
    тот же rect одновременно, а Windows не отдаёт файл, открытый соседним писателем
    (`WinError 32` на `os.replace` → 500 на `/preview`). Проигравший гонку тихо забирает
    файл победителя: кроп детерминирован, чей бы он ни был.
    """
    временный = '%s.%d-%d.part' % (цель, os.getpid(), threading.get_ident())
    try:
        им.save(временный, **kwargs)
        try:
            os.replace(временный, цель)
        except PermissionError:
            if not os.path.exists(цель):      # победителя нет — значит проблема настоящая
                raise
    finally:
        if os.path.exists(временный):
            try:
                os.remove(временный)
            except OSError:                   # победитель ещё держит — пусть досидит
                pass


def отмасштабировать(путь, md5, side):
    """Исходник до длинной стороны `side` — ровно как `paint_copy2.load_source`:
    LANCZOS, только если уменьшаем. Тайлы превью берутся отсюда, поэтому превью живёт
    в том же масштабе, что будущий лист."""
    from PIL import Image
    цель = os.path.join(config.ОТСМ, '%s_%d.png' % (md5, int(side)))
    if not os.path.exists(цель):
        им = Image.open(путь)
        а = __import__('numpy').asarray(им)
        if а.dtype == __import__('numpy').uint16:
            а = (а // 257).astype(__import__('numpy').uint8)
        им = Image.fromarray(а[..., :3]).convert('RGB')
        к = int(side) / float(max(им.size))
        if к < 1.0:
            им = им.resize((int(round(им.size[0] * к)), int(round(им.size[1] * к))),
                           Image.LANCZOS)
        сохранить_атомично(им, цель, format='PNG')
    with Image.open(цель) as им:
        return цель, им.size


def вырезать(отмш_путь, rect, имя):
    from PIL import Image
    цель = os.path.join(config.КРОПЫ, имя + '.png')
    if not os.path.exists(цель):
        with Image.open(отмш_путь) as им:
            сохранить_атомично(им.crop(rect), цель, format='PNG')
    return цель


def состояние_джоба(хр, воркер_, д):
    парам = json.loads(д['параметры'])
    ист = хр.источник_получить(д['источник_id']) or {}
    out = dict(ид=д['id'], статус=д['статус'], параметры=парам,
               команда=д['команда'], оценка=д['оценка'], длился=д['длился'],
               md5=д['md5'], ошибка=(д['ошибка'] or '')[-800:] or None,
               источник=os.path.basename(ист.get('путь', '')),
               миниатюра='/thumb/%d' % д['источник_id'] if ист else None,
               каталог=д['каталог'])
    if д['метрики']:
        try:
            out['метрики'] = json.loads(д['метрики'])
        except ValueError:
            pass
    пр = воркер_.прогресс.get(д['id'])
    if д['статус'] == 'running' and пр:
        out['прогресс'] = dict(пр, сек=round(time.time() - (д['начат'] or time.time())))
    return out


# ---------------------------------------------------------------------_routes
@app.post('/sources')
async def источник_добавить(request: Request):
    if request.headers.get('content-type', '').startswith('multipart/'):
        форма = await request.form()
        uploaded = форма.get('файл')
        if uploaded is None or not hasattr(uploaded, 'read'):
            raise HTTPException(400, 'файл не прислан')
        сырые = await uploaded.read()
        имя = re.sub(r'[^\w.\-]', '_', uploaded.filename or 'загрузка.png')
        путь = os.path.join(config.ЗАГРУЗКИ, '%d_%s' % (int(time.time() * 1000), имя))
        await asyncio.to_thread(open(путь, 'wb').write, сырые)
    else:
        тело = await request.json()
        путь = os.path.abspath(os.path.expanduser(str(тело.get('путь', '')).strip('"')))
        if not os.path.isfile(путь):
            raise HTTPException(404, 'файла нет: %s' % путь)
    try:
        md5, ш, в, мин = await asyncio.to_thread(подготовить_источник, путь)
    except OSError as е:
        raise HTTPException(400, 'не прочитал картинку: %s' % е)
    ид = app.state.хр.источник_добавить(путь, md5, ш, в, мин)
    парам = схема.по_умолчанию()
    отм, (со, во) = await asyncio.to_thread(отмасштабировать, путь, md5, парам['side'])
    return dict(id=ид, путь=путь, w=ш, h=в, scaled_w=со, scaled_h=во,
                thumb='/thumb/%d' % ид, md5=md5)


@app.get('/sources')
def источники_список():
    return [dict(id=и['id'], путь=и['путь'], w=и['шир'], h=и['выс'],
                 thumb='/thumb/%d' % и['id']) for и in app.state.хр.источники()]


@app.delete('/sources/{id}')
def источник_удалить(id: int):
    """Убрать источник из списка. Загруженный в uploads файл удаляем, только если его
    больше никто не зовёт (другие строки источника, джобы); диск с картинки — не трогаем."""
    хр = app.state.хр
    и = хр.источник_получить(id)
    if not и:
        raise HTTPException(404)
    with хр.замок:
        хр.соед.execute('DELETE FROM источник WHERE id=?', (id,))
        ещё = хр.соед.execute('SELECT 1 FROM источник WHERE путь=? LIMIT 1',
                              (и['путь'],)).fetchone()
        джобов = хр.соед.execute('SELECT 1 FROM джоб WHERE источник_id=? LIMIT 1',
                                 (id,)).fetchone()
        хр.соед.commit()
    try:
        os.remove(os.path.join(config.МИНИАТЮРЫ, и['миниатюра']))
    except OSError:
        pass
    тот_ли = os.path.normcase(os.path.dirname(и['путь'])) == os.path.normcase(config.ЗАГРУЗКИ)
    if ещё is None and джобов is None and тот_ли:
        try:
            os.remove(и['путь'])
        except OSError:
            pass
    return {'ок': True}


@app.get('/thumb/{id}')
def миниатюра(id: int):
    и = app.state.хр.источник_получить(id)
    if not и:
        raise HTTPException(404)
    путь = os.path.join(config.МИНИАТЮРЫ, и['миниатюра'])
    if not os.path.exists(путь):
        raise HTTPException(404)
    return FileResponse(путь, media_type='image/jpeg')


@app.get('/scaled/{id}')
async def масштабированный(id: int, side: int = 1400):
    """Отмасштабированный исходник — «фото» для вьювера в масштабе листа."""
    и = app.state.хр.источник_получить(id)
    if not и:
        raise HTTPException(404)
    путь, _ = await asyncio.to_thread(отмасштабировать, и['путь'], и['md5'], side)
    return FileResponse(путь, media_type='image/png')


@app.get('/params')
def параметры_схема():
    return dict(группы=схема.группы(), по_умолчанию=схема.по_умолчанию(),
                пресеты=схема.пресеты(), окружение=app.state.воркер.окружение)


async def превью_подготовить(тип, тело):
    """Общий путь /preview и /strip: ключ → файл в кэше, иначе кроп + превью-джоб."""
    хр = app.state.хр
    ид = int(тело.get('источник', 0))
    парам = dict(схема.по_умолчанию(), **(тело.get('параметры') or {}))
    и = хр.источник_получить(ид)
    if not и:
        raise HTTPException(404, 'источника нет')
    версия = app.state.окружение_версия
    отм, (со, во) = await asyncio.to_thread(отмасштабировать, и['путь'], и['md5'], парам['side'])

    if тип == 'тайл':
        р = тело.get('rect') or {}
        размер = int(парам['tile'])
        # x/y могут прийти явным null (UI до загрузки кадра) — берём центр кадра
        по_х = р.get('x') if р.get('x') is not None else (со - размер) / 2
        по_у = р.get('y') if р.get('y') is not None else (во - размер) / 2
        х = max(0, min(int(round(по_х)), со - размер))
        у = max(0, min(int(round(по_у)), во - размер))
        rect = [х, у, размер, размер]
        кроп = await asyncio.to_thread(вырезать, отм, (х, у, х + размер, у + размер),
                                       't_%s_%d_%d_%d_%d' % (и['md5'][:12], парам['side'],
                                                             х, у, размер))
        п2 = dict(парам, side=размер, полосы=1)
    else:                                    # шов-полоса: горизонтальная лента через центр
        высота = min(ШИРИНА_ШВА, во)
        у0 = (во - высота) // 2
        rect = [0, у0, со, высота]
        кроп = await asyncio.to_thread(вырезать, отм, (0, у0, со, у0 + высота),
                                       's_%s_%d_%d' % (и['md5'][:12], парам['side'], у0))
        п2 = dict(парам, side=со, полосы=3, ось='x')

    ключ = схема.ключ_превью(тип, и['md5'], парам, rect, версия)
    файл = os.path.join(config.КЭШ, ключ + '.png')
    if os.path.exists(файл):
        return FileResponse(файл, media_type='image/png',
                            headers={'X-Preview-Key': ключ})
    argv = ['x'] + схема.команда(п2, кроп, 'out', превью=True)
    задача = await app.state.воркер.превью(ключ, argv, файл, схема.окружение_джоба(п2))
    return JSONResponse(dict(статус='queued', ключ=ключ, тип=тип,
                             оценка=round(схема.оценка_тайла(dict(парам, tile=rect[2]
                                                                  if тип == 'тайл' else 1024)), 1)),
                        headers={'X-Preview-Key': ключ})


@app.post('/preview')
async def превью_запрос(request: Request):
    return await превью_подготовить('тайл', await request.json())


@app.post('/strip')
async def шов_превью(request: Request):
    return await превью_подготовить('шов', await request.json())


@app.get('/preview')
def превью_по_ключу(ключ: str):
    if not re.fullmatch(r'[0-9a-f]{40}', ключ):
        raise HTTPException(400, 'ключ не похож на sha1')
    файл = os.path.join(config.КЭШ, ключ + '.png')
    if not os.path.exists(файл):
        return JSONResponse(dict(статус='не готов'), status_code=404)
    return FileResponse(файл, media_type='image/png')


@app.post('/preview/cancel')
async def превью_отмена(request: Request):
    тело = await request.json()
    ключи = тело.get('ключи') or ([тело['ключ']] if 'ключ' in тело else [])
    return {'снято': [app.state.воркер.превью_отменить(к) for к in ключи]}


@app.post('/jobs')
async def джоб_добавить(request: Request):
    тело = await request.json()
    хр = app.state.хр
    ид_ист = int(тело.get('источник', 0))
    и = хр.источник_получить(ид_ист)
    if not и:
        raise HTTPException(404, 'источника нет')
    парам = dict(схема.по_умолчанию(), **(тело.get('параметры') or {}))
    оценка = схема.оценка_листа(парам, схема.пресеты())
    ид = хр.джоб_добавить(ид_ист, парам, оценка)
    argv = ['x'] + схема.команда(парам, и['путь'], os.path.join(config.ЛИСТЫ, 'job_%d' % ид))
    строка = схема.строка_команды(парам, и['путь'], os.path.join(config.ЛИСТЫ, 'job_%d' % ид))
    хр.джоб_обновить(ид, argv=json.dumps(argv), команда=строка)
    return состояние_джоба(хр, app.state.воркер, хр.джоб_получить(ид))


@app.get('/jobs')
def джобы_список():
    хр = app.state.хр
    return [состояние_джоба(хр, app.state.воркер, д) for д in хр.джобы()]


@app.post('/jobs/run')
async def работать():
    return {'статус': await app.state.воркер.запустить_очередь()}


@app.post('/jobs/{id}/cancel')
def джоб_отменить(id: int):
    if not app.state.воркер.отменить_джоб(id):
        raise HTTPException(404)
    return {'ок': True}


@app.delete('/jobs/{id}')
def джоб_удалить(id: int):
    д = app.state.хр.джоб_получить(id)
    if not д:
        raise HTTPException(404)
    if д['статус'] == 'running':
        raise HTTPException(400, 'сначала отмените')
    with app.state.хр.замок:
        app.state.хр.соед.execute('DELETE FROM джоб WHERE id=?', (id,))
        app.state.хр.соед.commit()
    return {'ок': True}


@app.get('/out/{id}/{file}')
def файл_джоба(id: int, file: str):
    д = app.state.хр.джоб_получить(id)
    if not д or not д['каталог']:
        raise HTTPException(404)
    имя = os.path.basename(file)
    if имя not in ДОПУСТИМЫЕ_ФАЙЛЫ:
        raise HTTPException(403, 'такого файла наружу нет')
    путь = os.path.join(д['каталог'], имя)
    if not os.path.exists(путь):
        raise HTTPException(404)
    return FileResponse(путь)


@app.get('/events')
async def события(request: Request):
    q = app.state.шина.подписаться()

    async def поток():
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    событие = await asyncio.wait_for(q.get(), 15)
                    yield 'data: %s\n\n' % json.dumps(событие, ensure_ascii=False)
                except asyncio.TimeoutError:
                    yield ': ping\n\n'
        finally:
            app.state.шина.отписаться(q)

    return StreamingResponse(поток(), media_type='text/event-stream',
                             headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


# ---------------------------------------------------------------------_startup
import contextlib


@contextlib.asynccontextmanager
async def lifespan(прил):
    config.пути_в_порядке()
    прил.state.хр = Хранилище(config.БД)
    прил.state.шина = worker.Шина()
    прил.state.воркер = worker.Воркер(прил.state.хр, прил.state.шина)
    окружение = await прил.state.воркер.проверить_окружение()
    прил.state.окружение_версия = (окружение.get('движок_git', '') +
                                   окружение.get('kistbox_md5', ''))
    print('окружение рендера:', json.dumps(окружение, ensure_ascii=False), flush=True)
    if not config.ФАК_РЕНДЕР and 'НЕДОСТУПЕН' in str(окружение.get('рендер', '')):
        print('ВНИМАНИЕ: интерпретатор рендера недоступен — рисовать будет нечем', flush=True)
    снято = прил.state.хр.кэш_почистить(config.КЭШ_ПОРОГ)
    if снято:
        print('кэш превью: LRU сбросил %d файлов' % снято, flush=True)
    сироты = [д for д in прил.state.хр.джобы() if д['статус'] == 'running']
    for д in сироты:                      # процесс жил в прошлом запуске — его уже нет
        прил.state.хр.джоб_обновить(д['id'], статус='failed',
                                    ошибка='сервер был перезапущен во время рендера')
    if сироты:
        print('осиротевшие джобы помечены сорванными:', [д['id'] for д in сироты], flush=True)
    yield


app.router.lifespan_context = lifespan

@app.middleware('http')
async def без_кэша_интерфейса(запрос, следующий):
    """Вёрстка и скрипты меняются чаще, чем о них помнит браузер: без этой строки после
    правки UI можно получить старый `style.css` (проверено — подсказки оставались старыми
    при обычном обновлении страницы). Картинки превью не трогаем: они под ключом-хэшем."""
    ответ = await следующий(запрос)
    if запрос.url.path.endswith(('.css', '.js', '.html')) or запрос.url.path == '/':
        ответ.headers['Cache-Control'] = 'no-cache'
    return ответ


app.mount('/', StaticFiles(directory=config.ВЕБ, html=True), name='веб')


if __name__ == '__main__':
    import threading
    import webbrowser

    import uvicorn

    url = 'http://%s:%d/' % (config.ХОСТ, config.ПОРТ)
    print('Кистью: %s  (рендер: %s)' % (url, config.RENDER_PY), flush=True)
    threading.Timer(1.2, webbrowser.open, [url]).start()
    uvicorn.run(app, host=config.ХОСТ, port=config.ПОРТ, log_level='info')
