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

    def test_revision_button_only_asks_for_missing_heights_and_saves_two_parts(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from openskp import SkpFile

        pic,text,_=load_reference(self.path,1)
        entry,=analyze(pic,text,"")["pdf_caption_items"]
        state=SimpleNamespace(analysis_revision=2,busy=False,error=Mock(),clear_questions=Mock(),
                              show_detail_actions=Mock(),questions_panel=None,details_actions=None,
                              status=Mock(),note=Mock(),ai_btn=Mock(),progress_finish=Mock(),
                              reference_focus=Mock(),confirm=Mock(),render=Mock())
        state.clear_model=lambda: App.clear_model(state)
        state.export_kreg_fixed_review=lambda e,active:App.export_kreg_fixed_review(state,e,active)
        state.confirm.get.return_value=True
        menu=Mock()
        menu.current.return_value=0
        buttons={}
        def make_button(*args,**kw):
            btn=Mock()
            btn.invoke.side_effect=kw["command"]
            buttons[kw["text"]]=btn
            return btn
        with TemporaryDirectory() as tmp, patch("app.ttk.Label"), \
                patch("app.ttk.Combobox",return_value=menu),patch("app.ttk.Button",side_effect=make_button), \
                patch("app.messagebox.askyesno") as confirm,patch("app.messagebox.showinfo"), \
                patch("app.simpledialog.askstring",side_effect=["200;210","200,5;1200"]) as values, \
                patch("app.filedialog.askdirectory",return_value=tmp) as choose:
            App.show_pdf_caption_items(state,[entry],2)
            button,=(b for k,b in buttons.items() if k.startswith("Salvar"))
            button.configure.assert_called_with(text="Informar alturas e salvar revisão (.skp)")
            App.export(state)
            state.error.reset_mock()
            choose.assert_not_called()
            button.invoke()
            state.error.assert_called_once()
            choose.assert_not_called()
            button.invoke()
            confirm.assert_not_called()
            self.assertIn("base das laterais",values.call_args.args[1])
            path,=Path(tmp).glob("*.skp")
            model=SkpFile.open(str(path)).parse()
            self.assertEqual(len({i.ref_idx for i in model.root.instances}),2)
            for part,z in zip(model.root.instances,(200.5,1200),strict=True):
                self.assertEqual(tuple(round(n*25.4,5) for n in part.matrix[9:12]),(19.05,0,z))
                definition=model.definitions[part.ref_idx]
                self.assertIn("altura informada",definition.name)
                for axis,expected in zip("xyz",(877.8875,266.7,19.05),strict=True):
                    coords=[getattr(v,axis) for v in definition.vertices.values()]
                    self.assertAlmostEqual((max(coords)-min(coords))*25.4,expected,places=5)
            state.analysis_revision+=1
            button.invoke()
            choose.assert_called_once()
