import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import fitz

from caderno_cotas import baseline, generate, score


class CadernoCotas(unittest.TestCase):
    def test_generated_holdout_has_only_input_pdfs_and_distinct_cases(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/'caderno'
            blocks=generate(root)
            self.assertEqual([len(blocks[k]) for k in ('exemplos','avaliacao')],[8,12])
            self.assertFalse(set(blocks['exemplos']) & set(blocks['avaliacao']))
            self.assertEqual({p.suffix for p in (root/'avaliacao').iterdir()},{'.pdf'})
            self.assertEqual(json.loads((root/'gabarito-reservado.json').read_text(encoding='utf-8')),
                             blocks['avaliacao'])
            with fitz.open(root/'avaliacao'/'16.pdf') as pdf:
                txt=pdf[0].get_text()
                self.assertIn('esquematicas',txt.lower())
                self.assertIn('Estante',txt)
            result,_=baseline(root)
            self.assertEqual(set(result),set(blocks['avaliacao']))

    def test_grader_distinguishes_omission_wrong_side_and_invention(self):
        gold={'folha':{'esquerda':{'kind':'painel','fields':{'largura':1010,'altura':None,'profundidade':18},'ask':['altura']},
                       'direita':{'kind':'painel','fields':{'largura':2020},'ask':[]}}}
        pred={'folha':{'esquerda':{'kind':'painel','fields':{'largura':2020,'altura':1100},'ask':['profundidade']},
                       'direita':{'kind':'painel','fields':{'largura':2020},'ask':[]}}}
        t=score(gold,pred)['total']
        self.assertEqual((t['certos'],t['errados'],t['omitidos'],t['chutes']),(1,1,1,1))
        self.assertEqual((t['perguntas_esperadas'],t['perguntas_certas'],t['perguntas_extras']),(1,0,1))
