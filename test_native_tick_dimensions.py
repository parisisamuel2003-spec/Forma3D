import os
import unittest
from unittest.mock import patch

import fitz

from native_tick_dimensions import _number_boxes, _vectors, extract


@unittest.skipUnless(os.environ.get("FORMA3D_QA_PORTO"), "requires Porto Esperidião PDF")
class SlashEndedDimensions(unittest.TestCase):
    def setUp(self):
        self.doc = fitz.open(os.environ["FORMA3D_QA_PORTO"])
        self.addCleanup(self.doc.close)
        self.page = self.doc[75]
        self.front = fitz.Rect(745, 630, 1070, 690)
        self.cut = fitz.Rect(1210, 481, 1320, 520)

    def test_labels_stay_separate_within_front_and_cut(self):
        rails = extract(self.page, self.front)
        self.assertEqual([d.printed for d in rails[:3]], ["1,03", "0,02", "1,03"])
        self.assertEqual(rails[0].right, rails[1].left)
        self.assertEqual(rails[1].right, rails[2].left)
        self.assertEqual([d.printed for d in extract(self.page, self.cut)], ["0,07", "0,48"])
        self.assertEqual([d.printed for d in extract(self.page, fitz.Rect(1210, 654, 1320, 700))],
                         ["0,44"])

    def test_same_view_with_page_moved(self):
        with fitz.open() as shifted:
            offset = (47, 33, 47, 33)
            p = shifted.new_page(width=self.page.rect.width+110, height=self.page.rect.height+100)
            p.show_pdf_page(self.page.rect+offset, self.doc, 75)
            self.assertEqual([d.printed for d in extract(p, self.cut+offset)], ["0,07", "0,48"])

    def test_numbers_without_endpoint_or_guide_do_not_count(self):
        vectors = list(_vectors(self.page, self.cut))
        for condition in (
            lambda a,b,c,d: abs(a-c) > 1 and abs(b-d) > 1,
            lambda a,b,c,d: abs(a-c) < .02 and abs(b-d) > 1,
        ):
            subset = [v for v in vectors if not (condition(*v) and
                       abs((v[0]+v[2])/2-1236.2) < .06)]
            with self.subTest(removed=len(vectors)-len(subset)):
                self.assertLess(len(subset), len(vectors))
                with patch("native_tick_dimensions._vectors", return_value=subset):
                    self.assertEqual(extract(self.page, self.cut), [])

    def test_competing_label_does_not_replace_cota(self):
        labels = list(_number_boxes(self.page, self.cut))
        box, = [box for n,box in labels if n == "0,48"]
        with patch("native_tick_dimensions._number_boxes", return_value=[*labels, ("0,47", box)]):
            self.assertEqual([d.printed for d in extract(self.page, self.cut)], ["0,07"])
