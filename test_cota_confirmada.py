import unittest

from cota_confirmada import check_proposal, read_item


def proposal(fields,kind='gaveteiro'):
    return {'kind':kind,'fields':fields,'ask':['altura','profundidade']}


class CotaConfirmada(unittest.TestCase):
    def test_number_printed_on_wrong_side_does_not_count(self):
        tags={'esquerda':['01 Gaveteiro com 3 gavetas','740 x 520 x 410 mm (LAP)'],
              'direita':['Gaveteiro com 5 gavetas','950 x 730 x 450 mm (LAP)']}
        r,audit=check_proposal(tags,{'esquerda':proposal({'largura':950,'altura':520,'gavetas':3}),
                                      'direita':proposal({'largura':740})})
        self.assertEqual(r['esquerda']['fields'],{'altura':520,'gavetas':3})
        self.assertEqual(r['direita']['fields'],{})
        self.assertIn('largura',audit['esquerda']['blocked'])
        self.assertFalse(r['esquerda']['ask'])  # already written, no question

    def test_conflict_blocks_only_its_axis_and_preserves_quantity(self):
        tag=['Gaveteiro com 7 gavetas','1,17m x 52 cm x 401 mm (LAP)',
             'Altura: 520 mm; Altura: 540 mm']
        r,a=check_proposal({'único':tag},{'único':proposal({'altura':520,'largura':1110})},recover=True)
        self.assertEqual(r['único']['fields'],{'largura':1170,'profundidade':401,'gavetas':7})
        self.assertEqual(r['único']['ask'],['altura'])
        self.assertEqual(a['único']['conflicts'],['altura'])
        self.assertEqual(a['único']['blocked'],['altura','largura'])

    def test_proportions_ambiguous_separator_and_package_are_never_proof(self):
        tag=['Estante','800 x 600 x 350 mm','Largura: 1.180 mm',
             'Profundidade interna: 300 mm','Altura da embalagem: 650 mm']
        e=read_item(tag)
        self.assertEqual(e.fields,{})
        r,a=check_proposal({'único':tag},{'único':proposal({'largura':1180},'estante')})
        self.assertEqual(r['único']['ask'],['largura','altura','profundidade'])

    def test_panel_depth_comes_from_its_mdf_not_a_hook(self):
        tag=['Painel com 3 ganchos','1,22 m x 87,5 cm (LA)','Gancho 47 mm','MDF de 22 mm']
        ev=read_item(tag)
        self.assertEqual(ev.fields,{'largura':1220,'altura':875,'profundidade':22,'ganchos':3})
        self.assertEqual(ev.source_rows['profundidade'],('mdf de 22 mm',))

    def test_unknown_and_multiple_titles_are_not_merged(self):
        self.assertIsNone(read_item(['Móvel','880 x 500 x 350 mm (LAP)']))
        self.assertIsNone(read_item(['Estante','880 x 500 x 350 mm (LAP)','Gaveteiro','Altura: 530 mm']))

    def test_unitless_tuple_and_invalid_order_are_safe(self):
        for raw in ('980 mm x 500 x 810 (LPA)','980 x 500 x 810 mm (LPP)',
                    '980 x 500 x 810 mm (LPA) ou 620 x 430 x 500 mm (LPA)'):
            with self.subTest(raw=raw):
                self.assertEqual(read_item(['Gaveteiro',raw]).fields,{})
