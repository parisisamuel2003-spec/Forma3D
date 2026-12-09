import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import fitz

from app import App
from native_side_chain_review import _geometry, _rows, read
from vision import analyze, load_reference


@unittest.skipUnless(os.environ.get("FORMA3D_QA_POUPEX"), "requires public POUPEX PDF")
class SideChainReview(unittest.TestCase):
    def test_new_real_sheet_keeps_note_and_four_cotas_separate(self):
        with fitz.open(os.environ["FORMA3D_QA_POUPEX"]) as doc:
            value, = read(doc[13])
            self.assertEqual(value["overall_printed"],"200")
            self.assertEqual(value["shelf_thickness_printed"],("1,8",)*4)
            self.assertEqual(value["shelf_note_mm"],25)
            self.assertIsNone(value["unit"])
            self.assertFalse(read(doc[12]))
            self.assertFalse(read(doc[14]))

    def test_refuses_mismatch_and_disconnected_extensions(self):
        with fitz.open(os.environ["FORMA3D_QA_POUPEX"]) as doc:
            p = doc[13]
            rails,guides,ticks,outlines = _geometry(p)
            self.assertTrue(read(p))
            # Remove a genuine shelf face, not just nearby annotation text.
            x,y,z = min(o for o in outlines if 440 < o[0] < 452 and 328 < o[1] < 340)
            with patch("native_side_chain_review._geometry",
                       return_value=(rails,guides,ticks,outlines-{(x,y,z)})):
                self.assertFalse(read(p))
            rows = list(_rows(p))
            r, = [r for s,r,d,red in rows if s=="1,8" and red and 440<r.x0<445]
            changed = [("2,5" if box == r else s,box,d,red) for s,box,d,red in rows]
            with patch("native_side_chain_review._rows",return_value=changed):
                self.assertFalse(read(p))

    def test_original_pdf_import_does_not_export_unconfirmed_model(self):
        im,text,_ = load_reference(os.environ["FORMA3D_QA_POUPEX"],page=13)
        with patch("vision._chat",side_effect=AssertionError("must not call AI")):
            result = analyze(im,text,"")
        item, = result["pdf_caption_items"]
        self.assertEqual(result["pieces"],[])
        self.assertIsNone(item["draft"])
        self.assertIn("25 mm",item["note"])
        self.assertIn("1,8",item["note"])
        state = SimpleNamespace(busy=False,ai_session={},visual_draft=item["draft"],error=Mock())
        with patch("app.filedialog.askdirectory") as choose:
            App.export_reference_volume(state)
            choose.assert_not_called()
