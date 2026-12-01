# -*- coding: utf-8 -*-
"""API-тесты (заглушка рендера): схема параметров, ключ кэша, команда, жизненный цикл, отмена."""
import time

import схема


# --------------------------------------------------------------------- чистые функции
def test_схема_параметров():
    п = схема.по_умолчанию()
    for ключ in ('side', 'seed', 'кисть', 'плотность', 'полосы', 'ось', 'гало',
                 'stages', 'fast', 'порядок', 'грунт', 'обзор', 'tile'):
        assert ключ in п, 'нет параметра %s' % ключ
    имена = {ф['ключ'] for _, _, поля in схема.СХЕМА for ф in поля}
    assert имена == set(п)


def test_пресеты_из_рецепта():
    пр = схема.пресеты()
    for имя, (к, п, г) in {'b085_p20': (0.85, 2.0, 160), 'b057_p28': (0.57, 2.8, 64),
                           'b040_p40': (0.40, 4.0, 48)}.items():
        assert имя in пр
        assert abs(пр[имя]['кисть'] - к) < 1e-9
        assert abs(пр[имя]['плотность'] - п) < 1e-9
        assert пр[имя]['гало'] == г


def test_команда_как_в_командной_строке():
    """Golden-набор параметров обязан собрать argv посимвольно как `ab_tail.прогон`."""
    argv = схема.команда(dict(side=1400, seed=5, stages='1234', fast=True, полосы=1,
                              обзор=False, кисть=1.0, плотность=1.0),
                         'С', 'О')
    assert argv == ['paint_copy2.py', '--src', 'С', '--out', 'О', '--side', '1400',
                    '--seed', '5', '--stages', '1234', '--fast', '--без-обзора']


def test_команда_полосами():
    argv = схема.команда(dict(side=2800, seed=5, stages='1234', fast=True, полосы=14,
                              ось='x', гало=160, кисть=0.85, плотность=2.0), 'С', 'О')
    assert argv[0] == 'paint_bands.py'
    assert ['--полосы', '14', '--ось', 'x', '--гало', '160'] == argv[-6:]
    assert '--кисть' in argv and '--плотность' in argv


def test_ключ_кэша():
    п = dict(side=1400, seed=5, кисть=0.85, плотность=2.0, stages='1234', fast=True)
    a = схема.ключ_превью('тайл', 'мд5', п, [10, 20, 512, 512], 'git1')
    assert a == схема.ключ_превью('тайл', 'мд5', п, [10, 20, 512, 512], 'git1')
    assert a != схема.ключ_превью('тайл', 'мд5', п, [10, 21, 512, 512], 'git1')     # rect
    assert a != схема.ключ_превью('тайл', 'мд5', dict(п, seed=6), [10, 20, 512, 512], 'git1')
    assert a != схема.ключ_превью('тайл', 'мд5', dict(п, кисть=0.57), [10, 20, 512, 512], 'git1')
    assert a != схема.ключ_превью('тайл', 'другой', п, [10, 20, 512, 512], 'git1')  # исходник
    assert a != схема.ключ_превью('тайл', 'мд5', п, [10, 20, 512, 512], 'git2')     # версия движка
    assert a != схема.ключ_превью('шов', 'мд5', п, None, 'git1')


# --------------------------------------------------------------------- HTTP
def test_params_эндпоинт(клиент):
    о = клиент.get('/params')
    assert о.status_code == 200
    ж = о.json()
    assert {'группы', 'по_умолчанию', 'пресеты'} <= set(ж)
    assert {'b085_p20', 'b057_p28', 'b040_p40'} <= set(ж['пресеты'])
    assert ж['окружение'].get('рендер'), 'воркер не проверил окружение рендера'


def test_загрузка_и_масштаб(клиент, источник):
    assert источник['w'] == 120 and источник['h'] == 80
    о = клиент.get('/thumb/%d' % источник['id'])
    assert o_ok(о) and о.headers['content-type'] == 'image/jpeg'
    о = клиент.get('/scaled/%d?side=48' % источник['id'])
    assert o_ok(о)
    from PIL import Image
    import io
    with Image.open(io.BytesIO(о.content)) as им:
        assert max(им.size) == 48, 'масштаб до длинной стороны не выстроен'


def test_источник_удаляют(клиент, источник):
    # источник-фикстура сеансовая — удаляем свою копию той же картинки, её не жалко
    ид = клиент.post('/sources', json={'путь': источник['путь']}).json()['id']
    assert o_ok(клиент.delete('/sources/%d' % ид))
    assert all(и['id'] != ид for и in клиент.get('/sources').json())
    assert клиент.get('/thumb/%d' % ид).status_code == 404
    assert клиент.delete('/sources/%d' % ид).status_code == 404
    assert источник['id'] in [и['id'] for и in клиент.get('/sources').json()]  # исходный жив


def o_ok(о):
    assert о.status_code == 200, о.text
    return True


def test_превью_кэш(клиент, источник):
    тело = {'источник': источник['id'], 'rect': {'x': 5, 'y': 5},
            'параметры': {'tile': 64, 'side': 1400}}
    о = клиент.post('/preview', json=тело)
    ключ = о.headers.get('X-Preview-Key')
    assert ключ, о.text
    if 'image' not in о.headers.get('content-type', ''):          # не в кэше → ждём прогон
        for _ in range(200):
            о = клиент.get('/preview', params={'ключ': ключ})
            if о.status_code == 200:
                break
            time.sleep(0.1)
    assert 'image' in о.headers.get('content-type'), 'превью не дождались'
    о2 = клиент.post('/preview', json=тело)                       # второй раз — прямо из кэша
    assert 'image' in о2.headers.get('content-type'), о2.text


def test_жизненный_цикл_джоба(клиент, источник):
    парам = {'side': 600, 'tile': 64, 'полосы': 2, 'ось': 'x', 'гало': 8, 'seed': 5}
    о = клиент.post('/jobs', json={'источник': источник['id'], 'параметры': парам})
    assert o_ok(о)
    дж = о.json()
    assert дж['статус'] == 'queued' and дж['оценка'] > 0
    assert 'paint_bands.py' in дж['команда'] and '--полосы 2' in дж['команда']
    assert o_ok(клиент.post('/jobs/run'))
    дж = ждать_статуса(клиент, дж['ид'], ('done', 'failed'), 60)
    assert дж['статус'] == 'done', дж.get('ошибка')
    assert дж['md5'] and len(дж['md5']) == 32
    assert o_ok(клиент.get('/out/%d/copy.png' % дж['ид']))
    assert o_ok(клиент.get('/out/%d/окружение.txt' % дж['ид']))
    assert клиент.get('/out/%d/copy.jsonl' % дж['ид']).status_code == 403   # наружу только список


def test_отмена(клиент, источник, monkeypatch):
    monkeypatch.setenv('STUB_SECS', '1.5')  # заглушка красит долго: успеваем снять
    парам = {'side': 600, 'tile': 64, 'полосы': 3, 'ось': 'x', 'гало': 8}
    дж = клиент.post('/jobs', json={'источник': источник['id'],
                                    'параметры': парам}).json()
    assert o_ok(клиент.post('/jobs/run'))
    дж = ждать_статуса(клиент, дж['ид'], ('running',), 30)
    assert o_ok(клиент.post('/jobs/%d/cancel' % дж['ид']))
    дж = ждать_статуса(клиент, дж['ид'], ('canceled', 'failed', 'done'), 30)
    assert дж['статус'] == 'canceled', дж


def ждать_статуса(клиент, ид, кортеж, сек):
    конец = time.time() + сек
    while time.time() < конец:
        дж = клиент.get('/jobs').json()
        дж = next(д for д in дж if д['ид'] == ид)
        if дж['статус'] in кортеж:
            return дж
        time.sleep(0.15)
    raise AssertionError('джоб %s не дошёл до %s за %d с' % (ид, кортеж, сек))
