import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

import fitz

from app import App,caption_route
from trf1_shelf_scan_qa import inspect
from vision import analyze,load_reference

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

    def test_import_runs_offline_and_cannot_save_any_geometry(self):
        pic,text,_=load_reference(Path(PDF),28)
        self.assertTrue(caption_route(pic))
        with patch("vision._chat",side_effect=AssertionError("must stay offline")):
            result=analyze(pic,text,"")
        self.assertFalse(result["pieces"])
        entry,=result["pdf_caption_items"]
        self.assertTrue(entry["bookcase_unverified"])
        self.assertIsNone(entry["draft"])
        self.assertIn("1.140, 1.440, 1.740 mm",entry["note"])
        state=SimpleNamespace(analysis_revision=2,busy=False,error=Mock(),clear_questions=Mock(),
                              show_detail_actions=Mock(),questions_panel=None,details_actions=None,
                              status=Mock(),note=Mock(),ai_btn=Mock(),progress_finish=Mock(),
                              reference_focus=Mock(),confirm=Mock(),render=Mock())
        state.clear_model=lambda: App.clear_model(state)
        state.confirm.get.return_value=True
        menu=Mock()
        menu.current.return_value=0
        buttons={}
        def make_button(*args,**kwargs):
            b=Mock()
            b.invoke.side_effect=kwargs["command"]
            buttons[kwargs["text"]]=b
            return b
        with patch("app.ttk.Label"),patch("app.ttk.Combobox",return_value=menu), \
                patch("app.ttk.Button",side_effect=make_button),patch("app.filedialog.askdirectory") as out:
            App.show_pdf_caption_items(state,[entry],2)
            save,=(b for label,b in buttons.items() if label.startswith("Salvar"))
            save.state.assert_called_with(["disabled"])
            save.invoke()
            App.export(state)
            out.assert_not_called()

    def test_embedded_ocr_reads_all_levels_without_ocr_executable(self):
        tess=os.getenv("FORMA3D_TESSDATA")
        self.assertTrue(tess and (Path(tess)/"eng.traineddata").is_file())
        with patch("trf1_shelf_scan_qa.shutil.which",return_value=None), \
                patch("trf1_shelf_scan_qa.subprocess.run",side_effect=AssertionError("no executable")):
            pic,text,_=load_reference(Path(PDF),28)
        with patch("vision._chat",side_effect=AssertionError("no fallback")):
            entry,=analyze(pic,text,"")["pdf_caption_items"]
        self.assertIn("1.140, 1.440, 1.740 mm",entry["note"])

    def test_missing_ocr_backends_show_block_instead_of_ai_fallback(self):
        with TemporaryDirectory() as empty, patch.dict(os.environ,{"FORMA3D_TESSDATA":empty}), \
                patch("trf1_shelf_scan_qa.shutil.which",return_value=None):
            pic,text,_=load_reference(Path(PDF),28)
        with patch("vision._chat",side_effect=AssertionError("no fallback")):
            entry,=analyze(pic,text,"")["pdf_caption_items"]
        self.assertIsNone(entry["draft"])
        self.assertIn("não está disponível",entry["note"])
        self.assertNotIn("1.140",entry["note"])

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
                tess=os.getenv("FORMA3D_TESSDATA")
                self.assertTrue(tess)
                for embedded in (True,False):
                    with self.subTest(embedded=embedded):
                        result=inspect(doc,tess,embedded=embedded)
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
