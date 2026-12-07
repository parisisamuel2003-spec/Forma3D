import unittest
from unittest.mock import Mock

from PIL import Image, ImageDraw

from ocr_vertical_localizado import Token, candidates, mapped_tokens


def paper(rails=(175,), guides=True):
    im=Image.new('RGB',(1000,800),'white')
    d=ImageDraw.Draw(im)
    for x in rails:
        d.line((x,180,x,620),fill='black',width=2)
        if guides:
            d.line((x,180,x+48,180),fill='black',width=2)
            d.line((x,620,x+48,620),fill='black',width=2)
    return im

class TestCotaVerticalLocalizada(unittest.TestCase):
    def test_maps_rotated_centers(self):
        self.assertEqual(list(mapped_tokens('431\n750,150: 48,1\n800,130: 28a')),
                         [Token('48.1',.15,.25)])
    def test_agreement_with_one_rail_keeps_only_candidate(self):
        ocr=Mock(side_effect=['500,150: 481\n325,650: 23','501,150: 481\n324,650: 23'])
        self.assertEqual(candidates(paper(),ocr),(Token('481',.15,.5),))
    def test_different_digits_near_same_rail_reject_even_with_matches_away(self):
        ocr=Mock(side_effect=['500,150: 481\n450,650: 431','501,150: 431\n450,650: 481'])
        self.assertEqual(candidates(paper(),ocr),())
    def test_optionally_two_rails_and_without_cross_guides_reject(self):
        for im in (paper(()),paper((175,),False),paper((175,196))):
            with self.subTest():
                self.assertEqual(candidates(im,Mock(return_value='500,150: 481')),())
    def test_two_tokens_in_same_region_reject(self):
        ocr=Mock(side_effect=['500,150: 481\n504,152: 431','501,150: 481'])
        self.assertEqual(candidates(paper(),ocr),())
