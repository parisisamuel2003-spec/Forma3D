from fractions import Fraction
import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import fitz

from app import App
from inch_fixed_shelf_diagnostic import _inch, inspect
from vision import analyze, load_reference


class InchLabels(unittest.TestCase):
    def test_joined_labels_from_vector_pdf_keep_fraction_exact(self):
        self.assertEqual(_inch('349⁄16"*'),Fraction(553,16))
        self.assertEqual(_inch('101⁄2"'),Fraction(21,2))
        self.assertEqual(_inch('11 1⁄4"'),Fraction(45,4))
        self.assertIsNone(_inch('113⁄16"'))
        self.assertIsNone(_inch('11 1⁄4'))


@unittest.skipUnless(os.environ.get("FORMA3D_QA_KREG_BOOKCASE"), "requires original Kreg plan")
class KregFixedShelf(unittest.TestCase):
    def setUp(self):
        self.path=os.environ["FORMA3D_QA_KREG_BOOKCASE"]
        self.doc=fitz.open(self.path)
        self.addCleanup(self.doc.close)

    def test_placement_is_proved_only_in_horizontal_axes(self):
        report=inspect(self.doc,1)
        self.assertEqual(report["fixed_size_mm"],(Fraction(70231,80),Fraction(2667,10),Fraction(381,20)))
        self.assertEqual(report["left_offset_from_outside_mm"],Fraction(381,20))
        self.assertEqual(report["front_offset_from_side_mm"],0)
        self.assertEqual(report["adjustable_suggested_width_mm"],Fraction(8763,10))
        self.assertEqual(report["fixed_heights_mm"],())
        self.assertFalse(report["technical_export_allowed"])

    def test_conflict_and_missing_instruction_do_not_inherit_default(self):
        pages=list(self.doc)
        pages[1]=Mock(rotation=0)
        pages[1].get_text.return_value=self.doc[1].get_text().replace('101⁄2"', '101⁄4"')
        class Doc(list):
            needs_pass=False
        self.assertIsNone(inspect(Doc(pages),1))
        pages[1]=self.doc[1]
        pages[2]=Mock(rotation=0)
        pages[2].get_text.return_value=self.doc[2].get_text().replace('with front of the Side','with back of the Side')
        self.assertIsNone(inspect(Doc(pages),1))

    def test_offline_import_does_not_open_export_dialog(self):
        for page in (1,2):
            im,text,_=load_reference(self.path,page)
            with patch("vision._chat",side_effect=AssertionError("offline diagnostic expected")):
                result=analyze(im,text,"")
            item,=result["pdf_caption_items"]
            self.assertIn("877,8875",item["note"])
            self.assertIn("alturas a escolher",item["note"])
            self.assertEqual(result["pieces"],[])
            state=SimpleNamespace(busy=False,ai_session={},visual_draft=item["draft"],error=Mock())
            with patch("app.filedialog.askdirectory") as choose:
                App.export_reference_volume(state)
                choose.assert_not_called()
