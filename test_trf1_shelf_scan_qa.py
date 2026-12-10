import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import fitz

from app import caption_route
from trf1_shelf_scan_qa import inspect
from vision import load_reference

PDF=os.getenv("FORMA3D_QA_TRF1")


@unittest.skipUnless(PDF and shutil.which("tesseract"),"requires original TRF1 PDF and Tesseract")
class Trf1ShelfScanTests(unittest.TestCase):
    def test_printed_chain_closes_on_public_scan_but_never_creates_geometry(self):
        with fitz.open(PDF) as doc:
            out=inspect(doc,os.getenv("FORMA3D_TESSDATA"))
        self.assertEqual(out["source_pages"],[28,29])
        self.assertEqual(out["outer_mm"],(800,450,2050))
        self.assertEqual(tuple(out["visible_labels_mm"].values()),(270,280,280,400,740,2050,1980))
        self.assertEqual(out["unallocated_height_mm"],80)
        self.assertEqual(out["thin_labels_ocr_mm"],[20]*4)
        self.assertEqual(out["fixed_shelf_bottoms_mm"],[1140,1440,1740])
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

    def test_missing_band_cannot_be_replaced_with_height_remainder(self):
        with TemporaryDirectory() as tmp, fitz.open(PDF) as original:
            path=Path(tmp)/"missing-band.pdf"
            page=original[28]
            page.add_redact_annot(fitz.Rect(426,237,434,244))
            page.apply_redactions(images=2,graphics=0,text=0)
            original.save(path)
            with fitz.open(path) as doc:
                result=inspect(doc,os.getenv("FORMA3D_TESSDATA"))
        self.assertIsNone(result["thin_labels_ocr_mm"][-1])
        self.assertEqual(result["fixed_shelf_bottoms_mm"],[])
        self.assertFalse(result["pieces"])

    def test_contradictory_thickness_leaves_no_certified_levels(self):
        long=[270,280,280,400,740,2050,1980]
        with fitz.open(PDF) as doc, patch("trf1_shelf_scan_qa._votes",side_effect=long),                 patch("trf1_shelf_scan_qa._short_value",side_effect=[20,20,20,30]):
            result=inspect(doc)
        self.assertEqual(result["unallocated_height_mm"],80)
        self.assertEqual(result["fixed_shelf_bottoms_mm"],[])
        self.assertFalse(result["technical_export_allowed"])
