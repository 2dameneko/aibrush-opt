"""Профиль прогона с нативными ядрами: куда ушло время после замен.

    python profile_native.py --side 700 --out p700_native.stats [--без] [--f32]
"""
import argparse
import cProfile
import os
import sys

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ЗДЕСЬ)

import native                                                # noqa: E402
import paint_copy2 as pc                                     # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=r'E:\Neural\photocraft\work\733\733_matte_final.png')
    ap.add_argument('--out', default=os.path.join(ЗДЕСЬ, 'out', '_prof'))
    ap.add_argument('--stats', default=os.path.join(ЗДЕСЬ, 'p_native.stats'))
    ap.add_argument('--side', type=int, default=700)
    ap.add_argument('--stages', default='1234')
    ap.add_argument('--seed', type=int, default=5)
    ap.add_argument('--без', action='store_true', help='без нативных ядер (эталон)')
    a = ap.parse_args()

    if not a.без:
        native.поставить()
    sys.argv = ['x', '--src', a.src, '--out', a.out, '--side', str(a.side),
                '--seed', str(a.seed), '--stages', a.stages, '--fast']
    p = cProfile.Profile()
    p.enable()
    pc.main()
    p.disable()
    p.dump_stats(a.stats)
    print('профиль →', a.stats)


if __name__ == '__main__':
    main()
