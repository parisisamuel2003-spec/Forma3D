import os
import unittest
from unittest.mock import patch

import fitz

from native_shelf_section_review import _geometry, _text, read


@unittest.skipUnless(os.environ.get("FORMA3D_QA_RIONOVO"), "requires public Rio Novo PDF")
class ShelfSectionReview(unittest.TestCase):
    def test_recover_two_shelves_without_using_bay_width(self):
        with fitz.open(os.environ["FORMA3D_QA_RIONOVO"]) as doc:
            p = doc[13]
            result = read(p,p.rect)
            self.assertEqual(len(result),2)
            self.assertEqual([(r["depth_mm"],r["thickness_mm"],r["width_mm"]) for r in result],
                             [(440,30,None),(440,30,None)])
            self.assertEqual([r["section_trace"][1] for r in result],[419.12,472.52])
            self.assertFalse(read(doc[12],doc[12].rect))
            self.assertFalse(read(doc[14],doc[14].rect))

    def test_does_not_borrow_each_measure_from_neighboring_shelf(self):
        with fitz.open(os.environ["FORMA3D_QA_RIONOVO"]) as doc:
            p = doc[13]
            text = list(_text(p))
            for missing in ("0.44","ESP.3CM"):
                keep = [row for row in text if not (row[0] == missing and row[1].y0 < 450)]
                with self.subTest(missing=missing), patch("native_shelf_section_review._text",return_value=keep):
                    result = read(p,p.rect)
                    self.assertEqual([r["section_trace"][1] for r in result],[472.52])

    def test_refuses_broken_leader_and_missing_units(self):
        with fitz.open(os.environ["FORMA3D_QA_RIONOVO"]) as doc:
            p = doc[13]
            black,blue,leaders,tips = _geometry(p,p.rect)
            with patch("native_shelf_section_review._geometry",
                       return_value=(black,blue,[],tips)):
                self.assertFalse(read(p,p.rect))
            text = [row for row in _text(p) if row[0] != "COTAS EM METROS"]
            with patch("native_shelf_section_review._text",return_value=text):
                self.assertFalse(read(p,p.rect))
