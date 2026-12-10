import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import fitz
from openskp import SkpFile

from app import App, caption_route
from vision import analyze, load_reference


@unittest.skipUnless(os.environ.get("FORMA3D_QA_PINE"), "requires original public plan")
class PineBookcaseImportTests(unittest.TestCase):
    def test_real_pdf_to_review_button_and_eight_part_skp(self):
        image,text,_=load_reference(os.environ["FORMA3D_QA_PINE"])
        self.assertTrue(caption_route(image))
        with patch("vision._chat",side_effect=AssertionError("must stay offline")):
            result=analyze(image,text,"")
        self.assertEqual(result["pieces"], [])
        entry,=result["pdf_caption_items"]
        self.assertTrue(entry["bookcase_review"])
        s=SimpleNamespace(analysis_revision=3,busy=False,error=Mock(),clear_questions=Mock(),
                          show_detail_actions=Mock(),questions_panel=None,details_actions=None,
                          status=Mock(),note=Mock(),ai_btn=Mock(),progress_finish=Mock(),
                          reference_focus=Mock(),confirm=Mock(),render=Mock())
        s.clear_model=lambda: App.clear_model(s)
        s.show_visual_draft=lambda d,r: App.show_visual_draft(s,d,r)
        buttons={}
        menu=Mock()
        menu.current.return_value=0

        def make_button(*args,**kwargs):
            b=Mock(**{"invoke.side_effect":kwargs["command"]})
            buttons[kwargs["text"]]=b
            return b

        with TemporaryDirectory() as folder, patch("app.ttk.Label"),                 patch("app.ttk.Combobox",return_value=menu),                 patch("app.ttk.Button",side_effect=make_button),                 patch("app.messagebox.askyesno",return_value=True) as confirm,                 patch("app.messagebox.showinfo"),                 patch("app.filedialog.askdirectory",return_value=folder) as choose:
            App.show_pdf_caption_items(s,[entry],s.analysis_revision)
            save,=[b for name,b in buttons.items() if name.startswith("Salvar")]
            save.configure.assert_called_with(text="Salvar estante para revisão (.skp)")
            save.state.assert_called_with(["!disabled"])
            self.assertEqual(len(s.parts),8)
            self.assertEqual(s.visual_draft["kind"],"partial")
            App.export(s)
            choose.assert_not_called()
            s.error.assert_called_once_with("A prévia parcial não pode ser exportada como modelo técnico.")
            save.invoke()
            self.assertIn("nominal",confirm.call_args.args[1])
            skp_path,=Path(folder).glob("*.skp")
            m=SkpFile.open(str(skp_path)).parse()
            self.assertEqual(len(m.root.instances),8)
            self.assertEqual(len({i.ref_idx for i in m.root.instances}),8)
            s.analysis_revision+=1
            save.invoke()
            choose.assert_called_once()

    def test_missing_placement_page_stays_in_diagnostics(self):
        with TemporaryDirectory() as d, fitz.open(os.environ["FORMA3D_QA_PINE"]) as src, fitz.open() as doc:
            path=Path(d)/"incomplete.pdf"
            doc.insert_pdf(src)
            doc.delete_page(5)
            doc.save(path)
            image,text,_=load_reference(path)
        with patch("vision._chat",side_effect=AssertionError("cannot guess missing heights")):
            result=analyze(image,text,"")
        entry,=result["pdf_caption_items"]
        self.assertTrue(entry["bookcase_unverified"])
        self.assertIsNone(entry["draft"])
        self.assertEqual(result["pieces"],[])
