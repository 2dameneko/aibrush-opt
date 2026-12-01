# -*- coding: utf-8 -*-
"""Найти в исходниках латинские буквы, затесавшиеся в кириллические имена.

Набор имён в этом проектеMixed: `кс_капли` (кириллица) и `кs_капли` (с латинской `s`) выглядят
одинаково, а Python видит два разных имени — молчаливый промах по словарю локалей.
`latin.py` печатает строки, где кириллическое слово содержит латинскую букву.

    python latin.py native.py chain_step.py
"""
import io
import re
import sys

СМЕСЬ = re.compile(r'[а-яА-ЯёЁ][а-яА-ЯёЁa-zA-Z_]*[a-zA-Z]')


def main():
    for путь in sys.argv[1:]:
        with io.open(путь, encoding='utf-8') as f:
            for n, строка in enumerate(f, 1):
                for совп in СМЕСЬ.findall(строка):
                    if совп in ('KIST', 'np', 'ctypes'):
                        continue
                    print('%s:%d  %s' % (путь, n, совп))


if __name__ == '__main__':
    main()
