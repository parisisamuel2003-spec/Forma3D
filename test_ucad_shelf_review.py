import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

import fitz
from openskp import SkpFile

from app import App,caption_route
from ucad_shelf_review import _rows,inspect,save_review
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


    def test_invalid_or_missing_answers_never_open_output(self):
        with fitz.open(PDF) as doc:
            report=inspect(doc)
        with TemporaryDirectory() as tmp:
            for raw,confirm in (("300;650;950",True),("300;650;660;1300",True),
                                ("300;650;950;1790",True),("300;950;650;1300",True),
                                ("300;650;950;1300",False)):
                with self.subTest(raw=raw,confirmed=confirm), self.assertRaises(ValueError):
                    save_review(tmp,report,raw,flush_confirmed=confirm)
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_review_button_requires_confirmed_front_and_user_supplied_heights(self):
        pic,text,_=load_reference(PDF,0)
        entry,=analyze(pic,text,"")["pdf_caption_items"]
        state=SimpleNamespace(analysis_revision=2,busy=False,error=Mock(),clear_questions=Mock(),
                              show_detail_actions=Mock(),questions_panel=None,details_actions=None,
                              status=Mock(),note=Mock(),ai_btn=Mock(),progress_finish=Mock(),
                              reference_focus=Mock(),confirm=Mock(),render=Mock())
        state.clear_model=lambda: App.clear_model(state)
        state.export_ucad_shelf_review=lambda e,active:App.export_ucad_shelf_review(state,e,active)
        state.confirm.get.return_value=True
        menu=Mock()
        menu.current.return_value=0
        buttons={}
        def make_button(*args,**kwargs):
            b=Mock()
            b.invoke.side_effect=kwargs["command"]
            buttons[kwargs["text"]]=b
            return b
        with TemporaryDirectory() as tmp, patch("app.ttk.Label"), \
                patch("app.ttk.Combobox",return_value=menu),patch("app.ttk.Button",side_effect=make_button), \
                patch("app.messagebox.askyesno",side_effect=[False,True]) as yes,patch("app.messagebox.showinfo"), \
                patch("app.simpledialog.askstring",return_value="350,5;690;1030;1370") as values, \
                patch("app.filedialog.askdirectory",return_value=tmp) as choose:
            App.show_pdf_caption_items(state,[entry],2)
            button,=(b for k,b in buttons.items() if k.startswith("Salvar"))
            button.configure.assert_called_with(text="Informar alturas e salvar revisão (.skp)")
            button.state.assert_called_with(["!disabled"])
            App.export(state)
            choose.assert_not_called()
            button.invoke()
            values.assert_not_called()
            choose.assert_not_called()
            button.invoke()
            values.assert_called_once()
            self.assertIn("sem recuo",yes.call_args.args[1])
            path,=Path(tmp).glob("*.skp")
            model=SkpFile.open(str(path)).parse()
            self.assertEqual(len({i.ref_idx for i in model.root.instances}),4)
            for part,z in zip(model.root.instances,(350.5,690,1030,1370),strict=True):
                self.assertEqual(tuple(round(n*25.4,5) for n in part.matrix[9:12]),(18,0,z))
                self.assertIn("altura informada",model.definitions[part.ref_idx].name)
            state.analysis_revision+=1
            button.invoke()
            choose.assert_called_once()
