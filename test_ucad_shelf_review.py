import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import fitz

from app import caption_route
from ucad_shelf_review import _rows,inspect
from vision import analyze,load_reference

PDF=os.getenv("FORMA3D_QA_UCAD")


@unittest.skipUnless(PDF,"requires the original uCAD bookshelf PDF")
class UCadShelfTests(unittest.TestCase):
    def test_metric_cut_and_horizontal_reference_without_positions(self):
        with fitz.open(PDF) as doc:
            out=inspect(doc)
        self.assertEqual(out["overall_mm"],(800,300,1800))
        self.assertEqual(out["cut_rows"]["C"],{"quantity":6,"size_mm":(764,294,18)})
        self.assertEqual(sum(p["quantity"] for p in out["cut_rows"].values()),10)
        self.assertEqual(out["horizontal_shelf_start_mm"],18)
        self.assertFalse(out["shelf_positions_mm"])
        self.assertFalse(out["pieces"])
        self.assertFalse(out["technical_export_allowed"])

    def test_conflicting_rounded_units_are_not_silently_picked(self):
        with fitz.open(PDF) as doc:
            blocks=doc[1].get_text("blocks")
        altered=[(*b[:4],b[4].replace('764 mm 30 1/16"','765 mm 30 1/16"'),*b[5:]) for b in blocks]
        self.assertIsNone(_rows(SimpleNamespace(get_text=lambda _:altered)))

    def test_import_offline_offers_diagnostic_instead_of_mesh(self):
        pic,text,_=load_reference(PDF,0)
        self.assertTrue(caption_route(pic))
        with patch("vision._chat",side_effect=AssertionError("no guessing with AI")):
            result=analyze(pic,text,"")
        entry,=result["pdf_caption_items"]
        self.assertIsNone(entry["draft"])
        self.assertTrue(entry["bookcase_unverified"])
        self.assertIn("a 18 mm da face esquerda externa",entry["note"])
        self.assertFalse(result["pieces"])
