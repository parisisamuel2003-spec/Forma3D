import unittest

from cota_ocr_duplo import caption_lines, verify
from cota_confirmada import read_item

A='Gaveteiro com 4 gavetas\n820 x 940 x 560 mm (LAP)\n900,919: 999'
B='Gaveteiro com 4 gavetas\n820 x 840 x 560 mm (LAP)\n999,1: 940'

class DoubleRead(unittest.TestCase):
    def test_one_disagreeing_digit_stays_open(self):
        r=verify(A,B)
        self.assertEqual(r.values,dict(largura=820,profundidade=560,gavetas=4))
        self.assertEqual(r.missing,('altura',))

    def test_coordinate_dump_is_not_measurement_evidence(self):
        self.assertEqual(len(caption_lines(A)),2)

    def test_two_headings_in_one_crop_are_refused(self):
        mixed='Painel\n713 x 840 mm (LA)\nGaveteiro com 3 gavetas\n777 x 810 x 447 mm (LAP)'
        self.assertIsNone(verify(mixed,mixed).kind)

    def test_title_disagreement_cannot_resolve_values(self):
        self.assertFalse(verify(A,A.replace('Gaveteiro','Estante')).values)

    def test_no_float_estimate_from_colon_unless_explicit(self):
        a='Painel\n1340 x 875 mm (LA)\nMDF de 25 mm'
        b='Painel\n1340 x 875 (LA)\nMDF de 25 mm'
        out=verify(a,b)
        self.assertEqual(out.values,{'profundidade':25})

    def test_colon_after_explicit_dimension_label_is_not_dropped(self):
        out=read_item(['Gaveteiro com 3 gavetas',
                       'Dimensões externas: 370 mm x 1,28 m x 69 cm (PLA)'])
        self.assertEqual(out.fields,dict(largura=1280,altura=690,profundidade=370,gavetas=3))
        self.assertEqual(read_item(['Gaveteiro','Embalagem: 370 x 1280 x 690 mm (PLA)']).fields,{})
