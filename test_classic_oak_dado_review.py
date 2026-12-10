from fractions import Fraction
import os
import unittest
from unittest.mock import patch

import fitz

from classic_oak_dado_review import inspect, _geometry
from vision import load_reference


@unittest.skipUnless(os.environ.get("FORMA3D_QA_CLASSIC_OAK"), "requires original public classic oak PDF")
class ClassicOakDadoReview(unittest.TestCase):
    def setUp(self):
        self.path=os.environ["FORMA3D_QA_CLASSIC_OAK"]
        self.doc=fitz.open(self.path)
        self.addCleanup(self.doc.close)
        self.view=fitz.Rect(45,57,200,344)

    def test_original_pdf_varying_width_and_depth_dimensions_never_mix_with_heights(self):
        result=inspect(self.doc,3,self.view)
        self.assertEqual(result["nominal_dado_top_heights_mm"],
                        tuple(Fraction(v) for v in ("114.3","457.2","800.1","1143")))
        self.assertEqual(result["nominal_size_mm"],
                        tuple(Fraction(v) for v in ("603.25","298.45","19.05")))
        self.assertEqual(result["left_offset_mm"],Fraction("9.525"))
        self.assertEqual(result["front_offset_mm"],Fraction("25.4"))
        self.assertFalse(result["actual_thickness_confirmed"])
        self.assertFalse(result["technical_export_allowed"])

    def test_missing_slot_or_guide_rejects_numbers_without_evidence(self):
        p=self.doc[3]
        slots,rails,guides,arrows=_geometry(p,self.view)
        missing=[g for g in guides if abs(g.y0-173.81)>.1]
        self.assertEqual(len(missing),len(guides)-1)
        for geom in ((slots[:-1],rails,guides,arrows),(slots,rails,missing,arrows)):
            with patch("classic_oak_dado_review._geometry",return_value=geom):
                self.assertIsNone(inspect(self.doc,3,self.view))

    def test_jig_region_does_not_borrow_shelf_cotas(self):
        self.assertIsNone(inspect(self.doc,3,fitz.Rect(150,430,566,720)))

    def test_importer_does_not_claim_this_experimental_reader_already_runs(self):
        image,_,_=load_reference(self.path,3)
        picked=image.info.get("forma3d_catalog_items",[])
        self.assertFalse(any(i.get("classic_oak_dado_review") for i in picked))
