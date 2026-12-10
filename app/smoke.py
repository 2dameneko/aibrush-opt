# -*- coding: utf-8 -*-
"""Ручная дымовая проверка живого сервера (curl-ом по-нашему): источники, превью, джобы."""
import json
import sys

import httpx

Б = httpx.Client(base_url='http://127.0.0.1:8199', timeout=60)

о = Б.get('/params')
print('params', о.status_code, sorted(о.json().get('пресеты', {})))

о = Б.post('/sources', json={'путь': sys.argv[1]})
print('sources', о.status_code, о.text[:300])
ид = о.json()['id']

о = Б.get('/thumb/%d' % ид)
print('thumb', о.status_code, о.headers.get('content-type'))

о = Б.get('/scaled/%d?side=1200' % ид)
print('scaled', о.status_code, о.headers.get('content-type'), len(о.content))

о = Б.post('/preview', json={'источник': ид, 'rect': {'x': 300, 'y': 200},
                             'параметры': {'tile': 64, 'side': 1200}})
ключ = о.headers.get('X-Preview-Key')
print('preview', о.status_code, о.headers.get('content-type'), ключ, о.text[:200])
if 'image' not in о.headers.get('content-type', ''):
    import time
    for _ in range(100):
        time.sleep(0.2)
        о = Б.get('/preview', params={'ключ': ключ})
        if о.status_code == 200:
            print('preview готов', о.status_code, len(о.content))
            break
    else:
        print('preview НЕ дождались', о.status_code, о.text[:200])

о = Б.post('/jobs', json={'источник': ид, 'параметры': {'side': 200, 'полосы': 2,
                                                        'гало': 8, 'tile': 64}})
print('jobs add', о.status_code, о.text[:300])
дж = о.json()['ид']
print('run', Б.post('/jobs/run').text)
import time
for _ in range(100):
    time.sleep(0.3)
    джоб = next(д for д in Б.get('/jobs').json() if д['ид'] == дж)
    if джоб['статус'] in ('done', 'failed'):
        break
print('job', джоб['статус'], джоб.get('md5'), (джоб.get('ошибка') or '')[:500])
о = Б.get('/out/%d/copy.png' % дж)
print('out copy.png', о.status_code, len(о.content))
