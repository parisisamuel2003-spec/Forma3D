import os
import shutil
import unittest
from unittest.mock import patch

import fitz

from native_named_vertical_candidates import discover
from native_vertical_review import Evidence


class AutomaticCandidates(unittest.TestCase):
    def sheet(self, axes=((240, 39, 300), (285, 39, 300)), aa_y=360):
        doc = fitz.open()
        p = doc.new_page()
        p.insert_text((60, 360), "DET_03-A - VISTA FRONTAL")
        p.insert_text((370, aa_y), "DET_03-A - CORTE AA")
        for x, y0, y1 in axes:
            p.draw_line((x,y0), (x,y1), width=.24)
            for y in (y0,y1):
                p.draw_line((x-3,y), (x+3,y), width=.24)
                p.draw_line((x-2,y-2), (x+2,y+2), width=.24)
        return doc

    def test_reads_two_labels_without_claiming_ownership(self):
        with self.sheet() as doc, patch("native_vertical_review._ocr", return_value="235"):
            result = discover(doc[0])
        self.assertEqual(set(result), {"same_printed_label", "candidate_marks", "code", "page_index"})
        self.assertTrue(result["same_printed_label"])
        self.assertEqual([e.axis_x for e in result["candidate_marks"]], [240,285])

    def test_keeps_conflicting_labels_visible(self):
        marks = (Evidence("78",240,39,300), Evidence("79",285,39,300))
        with self.sheet() as doc, patch("native_named_vertical_candidates.read_axis", side_effect=marks):
            result = discover(doc[0])
        self.assertFalse(result["same_printed_label"])
        self.assertEqual(result["candidate_marks"], marks)

    def test_refuses_extra_axis_or_disjoint_endpoints(self):
        for axes in [((240,39,300),(285,39,300),(310,39,300)),
                     ((240,39,300),(285,45,300))]:
            with self.subTest(axes=axes), self.sheet(axes) as doc, patch("native_vertical_review._ocr") as ocr:
                self.assertIsNone(discover(doc[0]))
                ocr.assert_not_called()

    def test_refuses_titles_in_different_rows(self):
        with self.sheet(aa_y=320) as doc, patch("native_vertical_review._ocr") as ocr:
            self.assertIsNone(discover(doc[0]))
            ocr.assert_not_called()

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_GRAMADO") and shutil.which("tesseract"),
                         "requires public Gramado PDF and OCR")
    def test_full_original_gramado_without_manual_columns(self):
        with fitz.open(os.environ["FORMA3D_QA_GRAMADO"]) as doc:
            self.assertIsNone(discover(doc[74]))
            for i, label in [(75, "235"),(76, "225")]:
                result = discover(doc[i])
                self.assertEqual(result["page_index"],i)
                self.assertEqual([e.printed for e in result["candidate_marks"]], [label,label])
                self.assertTrue(result["same_printed_label"])
            self.assertIsNone(discover(doc[77]))

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_PORTO"), "requires public Porto PDF")
    def test_porto_has_no_automatically_related_axes(self):
        with fitz.open(os.environ["FORMA3D_QA_PORTO"]) as doc:
            self.assertIsNone(discover(doc[72]))
