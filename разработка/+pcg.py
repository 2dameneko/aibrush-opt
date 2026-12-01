# -*- coding: utf-8 -*-
"""Формат состояния numpy PCG64: разложить на 6 u64 (как Rust `Pcg`) и собрать обратно."""

import numpy as np

М = (1 << 64) - 1


def из_numpy(б):
    с = б.bit_generator.state['state']
    ст, инк = int(с['state']), int(с['inc'])
    return [(ст >> 64) & М, ст & М, (инк >> 64) & М, инк & М,
            int(б.bit_generator.state.get('has_uint32', 0)),
            int(б.bit_generator.state.get('uinteger', 0))]


def в_numpy(у):
    б = np.random.PCG64()
    б.state = {'bit_generator': 'PCG64',
               'state': {'state': (у[0] << 64) | у[1], 'inc': (у[2] << 64) | у[3]},
               'has_uint32': int(у[4]), 'uinteger': int(у[5])}
    return np.random.Generator(б)


if __name__ == '__main__':
    г = np.random.Generator(np.random.PCG64(42))
    print('первые 6 u64:', [int(v) for v in г.bit_generator.random_raw(6)])
    у = из_numpy(г)
    print('состояние:', у)
    г2 = в_numpy(у)
    print('следующие 4:', [int(v) for v in г2.bit_generator.random_raw(4)])
