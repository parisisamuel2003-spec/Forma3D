import os
import shutil
import unittest
from unittest.mock import patch

import fitz

from native_named_sections import extract
from native_vertical_review import read


class VerticalReview(unittest.TestCase):
    def drawing(self, endings=(40, 250)):
        doc = fitz.open()
        p = doc.new_page()
        p.draw_line((100,40),(100,250),width=.24)
        for y in endings:
            p.draw_line((97,y),(103,y),width=.24)
            p.draw_line((98,y-2),(102,y+2),width=.24)
        return doc

    def test_numeric_only_and_full_evidence(self):
        with self.drawing() as doc, patch("native_vertical_review._ocr", return_value="235") as ocr:
            self.assertEqual(read(doc[0],fitz.Rect(96,35,104,255)).printed,"235")
            self.assertEqual(ocr.call_count,3)

    def test_refuse_missing_tick_before_ocr(self):
        with self.drawing((40,)) as doc, patch("native_vertical_review._ocr") as ocr:
            self.assertIsNone(read(doc[0],fitz.Rect(96,35,104,255)))
            ocr.assert_not_called()

    def test_refuse_disagreement(self):
        with self.drawing() as doc, patch("native_vertical_review._ocr", side_effect=["235","255","235"]):
            self.assertIsNone(read(doc[0],fitz.Rect(96,35,104,255)))

    def test_refuse_crop_without_endpoint(self):
        with self.drawing() as doc, patch("native_vertical_review._ocr") as ocr:
            self.assertIsNone(read(doc[0],fitz.Rect(96,60,104,255)))
            ocr.assert_not_called()

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_GRAMADO") and shutil.which("tesseract"),
                         "requires public Gramado PDF and OCR")
    def test_real_front_and_aa_independently_agree_on_either_sheet_not_across(self):
        # Manually selected cota columns, not pixel-derived furniture dimensions.
        bands = [(75, fitz.Rect(295,30,299,368), fitz.Rect(354,30,358,368), "235"),
                 (76, fitz.Rect(244,47,248,371), fitz.Rect(376,47,380,371), "225")]
        results = []
        with fitz.open(os.environ["FORMA3D_QA_GRAMADO"]) as doc:
            for idx, front, aa, expected in bands:
                page = doc[idx]
                named, = extract(page)
                self.assertEqual(named["page_index"], idx)
                self.assertEqual(named["sections"][0]["label"], "AA")
                paths = page.get_drawings()
                f, a = read(page, front, paths=paths), read(page, aa, paths=paths)
                self.assertIsNotNone(f)
                self.assertIsNotNone(a)
                self.assertEqual(f.printed, expected)
                self.assertEqual(a.printed, expected)
                results.append((f.printed,a.printed))
            self.assertNotEqual(results[0][0],results[1][1])
