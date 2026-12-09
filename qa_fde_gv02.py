"""Verify public FDE GV-02 answer keys; not a Forma3D product-recognition test.

Run: python qa_fde_gv02.py rev4.pdf rev2.pdf
Uses the two original PDFs linked in CONTINUAR.md. Windows in the answer key
are hand-reviewed PDF coordinates, not a general drawing parser.
"""
import argparse
import hashlib

import fitz

FILES = {
    4: 'd4815ef3c6a9ae3747ed397473dff834357146c3d862bd8131edcbc43a273ea5',
    2: 'ea83cefbff63fd4f5b6faf9c4a411654232d518c4b998c274d76a37a3fa329f4',
}
# L, P, A for each view or blank. A blank's third axis is its thickness.
CASES = {
    4: [
        (3, 'conjunto', (434, 500, 566), ((333,718), (256,635), (76,424))),
        (8, 'tampo da caixa', (434, 500, 18), ((231,71), (313,166), (364,250))),
        (8, 'base da caixa', (370, 462, 18), ((229,413), (314,520), (355,614))),
        (15, 'fundo da gaveta', (325, 430, 6), ((196,155), (340,307), (408,155))),
    ],
    2: [
        (3, 'conjunto', (434, 500, 567), ((349,724), (260,634), (42,413))),
    ]
}


def read_key(path, rev):
    with open(path, 'rb') as src:
        actual = hashlib.file_digest(src, 'sha256').hexdigest()
    if actual != FILES[rev]:
        raise ValueError(f'PDF nao corresponde a revisao original {rev}.')
    output = {}
    with fitz.open(path) as pdf:
        for page, title, expected, points in CASES[rev]:
            words = pdf[page - 1].get_text('words')
            values = []
            for x, y in points:
                found = [int(w) for left, top, _, _, w, *_ in words
                         if abs(left-x) <= 1.5 and abs(top-y) <= 1.5 and w.isdecimal()]
                if len(found) != 1:
                    raise ValueError(f'Leitura ambigua na revisao {rev}, pagina {page}: {found}')
                values.append(found[0])
            if tuple(values) != expected:
                raise ValueError(f'Revisao {rev}, pagina {page}, {title}: {values} != {expected}')
            output[title] = tuple(values)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rev4')
    parser.add_argument('rev2')
    args = parser.parse_args()
    a, b = read_key(args.rev4, 4), read_key(args.rev2, 2)
    if a['conjunto'][:2] != b['conjunto'][:2] or b['conjunto'][2] - a['conjunto'][2] != 1:
        raise ValueError('Esperava a diferenca de 1 mm entre revisoes.')
    print('Rev. 4:', a)
    print('Rev. 2:', b)
    print('Gabarito confirmado; nenhuma peca nem SKP gerado por este ensaio.')


if __name__ == '__main__':
    main()
