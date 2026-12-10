import os
from pathlib import Path
import shutil
import unittest
from unittest.mock import patch

import fitz

from app import caption_route
from trf1_shelf_scan_qa import inspect
from vision import load_reference

PDF=os.getenv("FORMA3D_QA_TRF1")


@unittest.skipUnless(PDF and shutil.which("tesseract"),"requires original TRF1 PDF and Tesseract")
class Trf1ShelfScanTests(unittest.TestCase):
    def test_new_public_scan_reads_seven_labels_but_does_not_invent_positions(self):
        with fitz.open(PDF) as doc:
            out=inspect(doc,os.getenv("FORMA3D_TESSDATA"))
        self.assertEqual(out["source_pages"],[28,29])
        self.assertEqual(out["outer_mm"],(800,450,2050))
        self.assertEqual(tuple(out["visible_labels_mm"].values()),(270,280,280,400,740,2050,1980))
        self.assertEqual(out["unallocated_height_mm"],80)
        self.assertEqual(out["thin_labels_ocr_mm"],[None]*4)
        self.assertEqual(out["pieces"],[])
        self.assertFalse(out["technical_export_allowed"])

    def test_candidate_does_not_apply_native_shaker_route(self):
        pic,_,_=load_reference(Path(PDF),28)
        self.assertFalse(caption_route(pic))
        self.assertNotIn("forma3d_native_panel",pic.info)

    def test_overall_height_conflict_aborts_before_using_less_reliable_labels(self):
        with fitz.open(PDF) as doc, patch("trf1_shelf_scan_qa._votes",return_value=2000) as ocr:
            self.assertIsNone(inspect(doc))
        self.assertEqual(ocr.call_count,7)
