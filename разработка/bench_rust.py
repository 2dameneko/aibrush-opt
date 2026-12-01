"""Эксперимент: Rust против numpy на горячих свёртках движка «Кисть».

Меряем ровно то, что ест время по профилю листа 1400 px (147 с):
  `_ровнять` → `_коробка` трижды подряд      (33,3 с, 19 %),
  `_коробка_цвет` дважды по полю каналов     (21,1 с, 12 %).

Что сравниваем:
  numpy-движок  — код движка слово в слово (pad + cumsum + разность + деление), ТЕМ ЖЕ типом;
  numpy-бережно — та же математика без аллокаций (np.add.accumulate(out=), буферы снаружи):
                  это честный «лучший numpy», чтобы отделить «язык виноват» от «структура кода»;
  rust          — kistbox.dll, тем же типом и в том же порядке операций → проверка побитовости;
  rust-f32      — сценарий «перевести выравнивание в float32» (поле V и так f32, но `_ровнять`
                  сегодня считает в f64: вдвое больше гонять по памяти).

Проверка правильности — np.array_equal, то есть ПОБИТОВОЕ совпадение, а не «по допуску».
Массивы — настоящие: dump_kist.py снимает их с реального прогона (размеры, радиусы, dtype).
"""
import ctypes
import os
import time

import numpy as np

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
DLL = os.environ.get('KISTBOX_DLL',
                      os.path.join(ЗДЕСЬ, 'kistbox', 'target', 'release', 'kistbox.dll'))
ДАМП = os.path.join(ЗДЕСЬ, 'kist_dumps.npz')


# ----------------------------------------------------------------- эталон: код движка
def коробка(a, r):
    """Слово в слово `кисть/укладка.py::_коробка` (np.pad → np.cumsum → разность → деление)."""
    k = 2 * r + 1
    c = np.cumsum(np.pad(a, ((r + 1, r), (0, 0))), axis=0)
    a = (c[k:] - c[:-k]) / k
    c = np.cumsum(np.pad(a, ((0, 0), (r + 1, r))), axis=1)
    return (c[:, k:] - c[:, :-k]) / k


def коробка_цвет(a, r):
    """Слово в слово `кисть/укладка.py::_коробка_цвет`."""
    k = 2 * r + 1
    C, H, Wд = a.shape
    b = np.zeros((C, H + k, Wд), a.dtype)
    b[:, r + 1:r + 1 + H] = a
    c = np.cumsum(b, axis=1)
    a = (c[:, k:] - c[:, :-k]) / k
    b = np.zeros((C, H, Wд + k), a.dtype)
    b[:, :, r + 1:r + 1 + Wд] = a
    c = np.cumsum(b, axis=2)
    return (c[:, :, k:] - c[:, :, :-k]) / k


def трижды(а, r):
    return коробка(коробка(коробка(а, r), r), r)


def дважды_цвет(а, r):
    return коробка_цвет(коробка_цвет(а, r), r)


# ----------------------------------------------------------------- «лучший numpy»
class Бережно:
    """Та же математика, но буферы живут снаружи и accumulate идёт в out=. Если это догоняет
    Rust, дело не в языке, а в структуре кода движка."""

    def __init__(self):
        self.пул = {}

    def _буферы(self, форма, r, тип):
        ключ = (форма, r, тип)
        if ключ not in self.пул:
            h, w = форма
            self.пул[ключ] = (np.zeros((h + 2 * r + 1, w), тип),
                              np.zeros((h, w + 2 * r + 1), тип),
                              np.empty((h, w), тип), np.empty((h, w), тип))
        return self.пул[ключ]

    def _проход(self, a, r, ответ):
        h, w = a.shape
        k = 2 * r + 1
        пад, стр, _, _ = self._буферы(a.shape, r, a.dtype)
        пад.fill(0)
        пад[r + 1:r + 1 + h] = a
        np.add.accumulate(пад, axis=0, out=пад)
        np.subtract(пад[k:k + h], пад[:h], out=ответ)
        ответ /= k
        стр.fill(0)
        стр[:, r + 1:r + 1 + w] = ответ
        np.add.accumulate(стр, axis=1, out=стр)
        np.subtract(стр[:, k:k + w], стр[:, :w], out=ответ)
        ответ /= k
        return ответ

    def трижды(self, a, r):
        _, _, o1, o2 = self._буферы(a.shape, r, a.dtype)
        x = self._проход(a, r, o1)
        x = self._проход(x, r, o2)
        return self._проход(x, r, o1)


# ----------------------------------------------------------------- Rust
class Коробка:
    def __init__(self, путь=DLL):
        self.б = ctypes.CDLL(путь)
        указ = [ctypes.c_void_p] * 3
        размеры = [ctypes.c_size_t] * 3
        for им in ('box_one_f32', 'box_triple_f32', 'box_one_f64', 'box_triple_f64',
                   'box_triple_f64acc'):
            f = getattr(self.б, им)
            f.argtypes = указ + размеры
            f.restype = None
        for им in ('box_channels2_f32', 'box_channels2_f64'):
            f = getattr(self.б, им)
            f.argtypes = указ + [ctypes.c_size_t] * 4
            f.restype = None
        self.б.scratch_len.argtypes = размеры
        self.б.scratch_len.restype = ctypes.c_size_t
        self.пинг = self.б.ping()

    @staticmethod
    def укаж(a):
        return ctypes.c_void_p(a.ctypes.data)

    def длина_scratch(self, h, w, r):
        return self.б.scratch_len(h, w, r)

    def _ф(self, имя, тип):
        return getattr(self.б, имя + ('_f32' if тип == np.float32 else '_f64'))

    def один(self, a, out, скреч, r):
        self._ф('box_one', a.dtype)(self.укаж(a), self.укаж(out), self.укаж(скреч), *a.shape, r)
        return out

    def трижды(self, a, out, скреч, r):
        self._ф('box_triple', a.dtype)(self.укаж(a), self.укаж(out), self.укаж(скреч), *a.shape, r)
        return out

    def дважды_цвет(self, a, out, скреч, r):
        self._ф('box_channels2', a.dtype)(self.укаж(a), self.укаж(out), self.укаж(скреч),
                                          a.shape[0], a.shape[1], a.shape[2], r)
        return out


# ----------------------------------------------------------------- замер
def раз(ф, массив, n, warm=2):
    for _ in range(warm):
        ф(массив)
    t = time.perf_counter()
    for _ in range(n):
        ф(массив)
    return (time.perf_counter() - t) / n


def строка(форма, r):
    return '×'.join(str(x) for x in форма) if len(форма) == 2 else '%s %s' % (форма[0], '×'.join(map(str, форма[1:])))


def main():
    d = np.load(ДАМП)
    к = Коробка()
    print('dll:', os.path.basename(DLL), '· ping =', к.пинг)
    индексы = [int(k[2:]) for k in d.files if k.startswith('a_') and k[2:].isdigit()]
    индексы.sort()
    выбор = индексы[:34] + sorted(индексы, key=lambda i: -int(np.prod(d['a_%d' % i].shape)))[:8]
    выбор = sorted(set(выбор))
    бер = Бережно()

    print('\n=== `_ровнять`: `_коробка` трижды (поле V) ===')
    print('%12s %4s %5s %9s %13s %9s %9s  %s'
          % ('форма', 'r', 'тип', 'numpy', 'numpy-бережно', 'rust', 'rust-f32', 'побитово'))
    с = {k: 0.0 for k in ('нп', 'бер', 'рс', 'р32')}
    for i in выбор:
        a, r, эталон = d['a_%d' % i], int(d['r_%d' % i]), d['out_%d' % i]
        h, w = a.shape
        скреч = np.zeros(к.длина_scratch(h, w, r), a.dtype)
        out = np.empty_like(a)
        t_нп = раз(lambda x: трижды(x, r), a, 3)
        t_бер = раз(lambda x: бер.трижды(x, r), a, 3)
        к.трижды(a, out, скреч, r)
        точный = np.array_equal(out, трижды(a, r))
        t_рс = раз(lambda x: к.трижды(x, out, скреч, r), a, 3)
        a32 = np.ascontiguousarray(a, np.float32)
        ск32 = np.zeros(к.длина_scratch(h, w, r), np.float32)
        о32 = np.empty_like(a32)
        к.трижды(a32, о32, ск32, r)
        ошибка = float(np.abs(о32 - эталон).max())
        t_р32 = раз(lambda x: к.трижды(a32, о32, ск32, r), a, 3)
        print('%12s %4d %5s %8.2fмс %12.2fмс %8.2fмс %8.2fмс  %s (f32 ошибка %.1e)'
              % ('%d×%d' % (h, w), r, a.dtype.name, 1e3 * t_нп, 1e3 * t_бер, 1e3 * t_рс,
                 1e3 * t_р32, 'да' if точный else 'НЕТ', ошибка))
        с['нп'] += t_нп
        с['бер'] += t_бер
        с['рс'] += t_рс
        с['р32'] += t_р32
    print('итого: numpy %.1f мс · бережно %.1f мс (×%.2f) · rust %.1f мс (×%.2f) · '
          'rust-f32 %.1f мс (×%.2f)' % (1e3 * с['нп'], 1e3 * с['бер'], с['нп'] / с['бер'],
                                        1e3 * с['рс'], с['нп'] / с['рс'],
                                        1e3 * с['р32'], с['нп'] / с['р32']))

    print('\n=== `_коробка_цвет` дважды (поле каналов) ===')
    print('%14s %4s %5s %9s %13s %9s  %s' % ('форма', 'r', 'тип', 'numpy', 'numpy-бережно',
                                             'rust', 'побитово'))
    ц = {k: 0.0 for k in ('нп', 'бер', 'рс')}
    for i in индексы[:24]:
        if 'ca_%d' % i not in d.files:
            continue
        a, r = d['ca_%d' % i], int(d['cr_%d' % i])
        c, h, w = a.shape
        скреч = np.zeros(к.длина_scratch(h, w, r), a.dtype)
        out = np.empty_like(a)
        t_нп = раз(lambda x: дважды_цвет(x, r), a, 3)
        к.дважды_цвет(a, out, скреч, r)
        точный = np.array_equal(out, дважды_цвет(a, r))
        t_рс = раз(lambda x: к.дважды_цвет(x, out, скреч, r), a, 3)

        def бер_цвет(x):
            o = np.empty_like(x)
            o1 = бережно_проход_цвет(x, r, o)
            return бережно_проход_цвет(o1, r, o)

        t_бер = раз(бер_цвет, a, 3)
        print('%8s %14s %4d %5s %8.2fмс %12.2fмс  %s'
              % ('', '%d×%d×%d' % (c, h, w), r, a.dtype.name, 1e3 * t_нп, 1e3 * t_бер,
                 'да' if точный else 'НЕТ'))
        print('%36s %8.2fмс' % ('rust →', 1e3 * t_рс))
        ц['нп'] += t_нп
        ц['бер'] += t_бер
        ц['рс'] += t_рс
    print('итого: numpy %.1f мс · бережно %.1f мс (×%.2f) · rust %.1f мс (×%.2f)'
          % (1e3 * ц['нп'], 1e3 * ц['бер'], ц['нп'] / ц['бер'], 1e3 * ц['рс'], ц['нп'] / ц['рс']))


буфер_цвета = {}


def бережно_проход_цвет(a, r, out):
    """`_коробка_цвет` без аллокаций."""
    k = 2 * r + 1
    C, H, W = a.shape
    ключ = (a.shape, r)
    if ключ not in буфер_цвета:
        буфер_цвета[ключ] = (np.zeros((C, H + k, W), a.dtype), np.zeros((C, H, W + k), a.dtype))
    б1, б2 = буфер_цвета[ключ]
    б1.fill(0)
    б1[:, r + 1:r + 1 + H] = a
    np.add.accumulate(б1, axis=1, out=б1)
    np.subtract(б1[:, k:k + H], б1[:, :H], out=out)
    out /= k
    б2.fill(0)
    б2[:, :, r + 1:r + 1 + W] = out
    np.add.accumulate(б2, axis=2, out=б2)
    np.subtract(б2[:, :, k:k + W], б2[:, :, :W], out=out)
    out /= k
    return out


if __name__ == '__main__':
    main()
