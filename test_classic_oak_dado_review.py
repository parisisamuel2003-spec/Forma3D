from fractions import Fraction
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import fitz

from classic_oak_dado_review import inspect, _geometry
from app import App
from vision import analyze, load_reference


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

    def _offline_import(self,path,page_index):
        image,text,_=load_reference(path,page_index)
        with patch("vision._chat",side_effect=AssertionError("expected local diagnostic without AI")):
            result=analyze(image,text,"")
        item,=result["pdf_caption_items"]
        self.assertEqual(result["pieces"],[])
        self.assertIsNone(item["draft"])
        return item

    def test_actual_import_offline_requires_actual_thickness_and_blocks_export(self):
        item=self._offline_import(self.path,3)
        self.assertTrue(item["classic_oak_dado_review"])
        self.assertIn("114,3 / 457,2 / 800,1 / 1143",item["note"])
        self.assertIn("espessura real",item["note"])
        state=SimpleNamespace(busy=False,ai_session={},visual_draft=item["draft"],error=Mock())
        with patch("app.filedialog.askdirectory") as choose:
            App.export_reference_volume(state)
            choose.assert_not_called()

    def test_repaginated_view_still_works_but_missing_instructions_block(self):
        source=self.doc
        with TemporaryDirectory() as tmp:
            for has_instructions in (True,False):
                with self.subTest(has_instructions=has_instructions),fitz.open() as translated:
                    if has_instructions:
                        translated.insert_pdf(source,from_page=2,to_page=2)
                    original=source[3].rect
                    new=translated.new_page(width=original.width+68,height=original.height+60)
                    new.show_pdf_page(original+(27,21,27,21),source,3)
                    path=str(Path(tmp)/(str(has_instructions)+".pdf"))
                    translated.save(path)
                item=self._offline_import(path,int(has_instructions))
                self.assertEqual(bool(item.get("classic_oak_dado_review")),has_instructions)
                if not has_instructions:
                    self.assertIn("encaixes não confirmados",item["status"])
