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

PDF=os.getenv("FORMA3D_QA_SHAKER")


@unittest.skipUnless(PDF,"requires published Shaker plan")
class ShakerShelfImportTests(unittest.TestCase):
    def entry(self,path,page):
        pic,text,_=load_reference(path,page)
        self.assertTrue(caption_route(pic))
        with patch("vision._chat",side_effect=AssertionError("no AI fallback")):
            result=analyze(pic,text,"")
        self.assertFalse(result["pieces"])
        entry,=result["pdf_caption_items"]
        return entry

    def test_import_and_review_export_uses_cabinet_origin(self):
        entry=self.entry(PDF,20)
        self.assertIn("shaker_shelf_review",entry)
        state=SimpleNamespace(analysis_revision=4,busy=False,error=Mock(),clear_questions=Mock(),
                              show_detail_actions=Mock(),questions_panel=None,details_actions=None,
                              status=Mock(),note=Mock(),ai_btn=Mock(),progress_finish=Mock(),
                              reference_focus=Mock(),confirm=Mock(),render=Mock())
        state.clear_model=lambda: App.clear_model(state)
        state.show_visual_draft=lambda d,r: App.show_visual_draft(state,d,r)
        menu=Mock()
        menu.current.return_value=0
        buttons={}
        def button(*args,**kwargs):
            m=Mock()
            m.invoke.side_effect=kwargs["command"]
            buttons[kwargs["text"]]=m
            return m

        with TemporaryDirectory() as tmp, patch("app.ttk.Label"), \
                patch("app.ttk.Combobox",return_value=menu), patch("app.ttk.Button",side_effect=button), \
                patch("app.messagebox.askyesno",return_value=True) as confirm, \
                patch("app.messagebox.showinfo"), patch("app.filedialog.askdirectory",return_value=tmp) as choose:
            App.show_pdf_caption_items(state,[entry],state.analysis_revision)
            save,=(b for label,b in buttons.items() if label.startswith("Salvar"))
            save.configure.assert_called_with(text="Salvar prateleiras para revisão (.skp)")
            save.state.assert_called_with(["!disabled"])
            self.assertEqual(len(state.parts),2)
            App.export(state)
            choose.assert_not_called()
            save.invoke()
            self.assertIn("apenas as duas prateleiras",confirm.call_args.args[1])
            path,=Path(tmp).glob("*.skp")
            skp=SkpFile.open(str(path)).parse()
            self.assertEqual(len({instance.ref_idx for instance in skp.root.instances}),2)
            self.assertEqual([tuple(round(n*25.4,5) for n in i.matrix[9:12]) for i in skp.root.instances],
                             [(12.7,0,158.75),(12.7,0,311.15)])
            state.analysis_revision+=1
            save.invoke()
            choose.assert_called_once()

    def test_selected_profile_without_cut_list_stays_in_review_only(self):
        with TemporaryDirectory() as tmp, fitz.open(PDF) as src, fitz.open() as doc:
            path=Path(tmp)/"missing-list.pdf"
            doc.insert_pdf(src,from_page=20,to_page=20)
            doc.save(path)
            entry=self.entry(path,0)
        self.assertTrue(entry["bookcase_unverified"])
        self.assertNotIn("shaker_shelf_review",entry)
        self.assertIsNone(entry["draft"])
        self.assertIn("Nenhum SKP liberado",entry["note"])
