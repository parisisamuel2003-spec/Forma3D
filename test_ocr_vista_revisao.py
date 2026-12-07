import unittest
from unittest.mock import Mock

from PIL import Image, ImageDraw

from ocr_vista_revisao import Vista, localizar_altura


FRENTE = Vista("frente", (.25, .25, .60, .75))
LATERAL = Vista("lateral", (.74, .25, .84, .75))


def prancha(*, espelho=False, imita=False, deslocada=False, duplicada=False):
    im = Image.new("L", (1000, 800), 255)
    d = ImageDraw.Draw(im)
    for x0, y0, x1, y1 in (FRENTE.box, LATERAL.box):
        d.rectangle((x0*1000,y0*800,x1*1000,y1*800), outline=0, width=2)
    x, edge = (660,600) if espelho else (195,250)
    y0, y1 = (220,620) if deslocada else (200,600)
    d.line((x,y0,x,y1), fill=0, width=2)
    end = edge if not imita else (edge+34 if espelho else edge-34)
    for y in (y0,y1):
        d.line((x,y,end,y), fill=0, width=2)
    if duplicada:
        d.line((180,y0,180,y1), fill=0, width=2)
        for y in (y0,y1):
            d.line((180,y,edge,y), fill=0, width=2)
    return im


class RevisaoFoto(unittest.TestCase):
    def test_associates_only_the_contiguous_view_and_never_returns_value(self):
        ocr = Mock(side_effect=["500,170: 681"]*2 + [""]*2)
        result = localizar_altura(prancha(), ocr, (LATERAL,FRENTE))
        self.assertEqual([(r.vista,r.eixo) for r in result], [("frente","altura")])
        self.assertNotIn("681", repr(result))

    def test_other_rotation_and_other_side(self):
        ocr = Mock(side_effect=[""]*2 + ["500,310: 864"]*2)
        result = localizar_altura(prancha(espelho=True), ocr, (FRENTE,))
        self.assertEqual([r.vista for r in result], ["frente"])
        self.assertAlmostEqual(result[0].regiao[0], .665)

    def test_false_rail_wrong_extent_and_two_rails(self):
        for flags in ({"imita":True}, {"deslocada":True}, {"duplicada":True}):
            with self.subTest(flags=flags):
                ocr = Mock(side_effect=["500,169: 617"]*2 + [""]*2)
                self.assertEqual(localizar_altura(prancha(**flags), ocr, (FRENTE,)), ())

    def test_disagreement_and_unknown_views(self):
        ocr = Mock(side_effect=["500,170: 431","500,170: 481","",""])
        self.assertEqual(localizar_altura(prancha(), ocr, (FRENTE,)), ())
        ocr = Mock(side_effect=["500,170: 481"]*2 + [""]*2)
        self.assertEqual(localizar_altura(prancha(), ocr, (LATERAL,)), ())

    def test_ambiguous_owners_invalidates_both(self):
        ocr = Mock(side_effect=["500,170: 481"]*2 + [""]*2)
        self.assertEqual(localizar_altura(prancha(), ocr, (
            FRENTE, Vista("outra", FRENTE.box))), ())
