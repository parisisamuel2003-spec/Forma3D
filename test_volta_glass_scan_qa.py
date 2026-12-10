import os
from pathlib import Path
import unittest
from unittest.mock import patch

import fitz

from app import caption_route
from vision import analyze,load_reference
from volta_glass_scan_qa import inspect

PDF=os.getenv("FORMA3D_QA_VOLTA")
TESS=os.getenv("FORMA3D_TESSDATA")


@unittest.skipUnless(PDF and TESS,"requires original public plan and local OCR data")
class VoltaScanTests(unittest.TestCase):
    def test_thickness_from_note_corroborated_but_positions_unconfirmed(self):
        with fitz.open(PDF) as doc:
            result=inspect(doc,Path(TESS).resolve())
        self.assertEqual(result["source_pages"],[2,28])
        self.assertEqual(result["outer_mm"],(1450,300,3000))
        self.assertEqual(result["shelf_count_in_spec"],4)
        self.assertEqual(result["shelf_thickness_mm"],10)
        self.assertEqual(result["ocr_height_labels_mm"],[None]*6)
        self.assertFalse(result["positions_mm"])
        self.assertFalse(result["pieces"])
        self.assertFalse(result["technical_export_allowed"])

    def test_conflicting_thickness_is_not_overridden_by_document_spec(self):
        with fitz.open(PDF) as doc, patch("volta_glass_scan_qa._callout",return_value=12):
            self.assertIsNone(inspect(doc,TESS)["shelf_thickness_mm"])

    def test_import_is_diagnostic_with_no_technical_export_or_ai(self):
        im,text,_=load_reference(PDF,27)
        self.assertTrue(caption_route(im))
        with patch("vision._chat",side_effect=AssertionError("no AI")):
            out=analyze(im,text,"")
        entry,=out["pdf_caption_items"]
        self.assertIsNone(entry["draft"])
        self.assertTrue(entry["bookcase_unverified"])
        self.assertIn("vidro de 10 mm",entry["note"])
        self.assertFalse(out["pieces"])
