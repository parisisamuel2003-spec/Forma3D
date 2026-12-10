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

    def test_revision_export_needs_real_thickness_and_confirmed_top(self):
        from openskp import SkpFile
        from classic_oak_dado_review import place_for_review

        entry=self._offline_import(self.path,3)
        evidence=entry["dado_review_answers"]
        for raw,aligned in (("18,25",False),("19,06",True),("0",True),("18 mm",True)):
            with self.subTest(raw=raw,aligned=aligned),self.assertRaises(ValueError):
                place_for_review(evidence,raw,top_aligned=aligned)
        state=SimpleNamespace(analysis_revision=2,busy=False,error=Mock(),clear_questions=Mock(),
                              show_detail_actions=Mock(),questions_panel=None,details_actions=None,
                              status=Mock(),note=Mock(),ai_btn=Mock(),progress_finish=Mock(),
                              reference_focus=Mock(),confirm=Mock(),render=Mock())
        state.clear_model=lambda: App.clear_model(state)
        state.export_dado_shelf_review=lambda e,active:App.export_dado_shelf_review(state,e,active)
        state.confirm.get.return_value=True
        menu=Mock()
        menu.current.return_value=0
        buttons={}
        def make_button(*args,**kw):
            result=Mock()
            result.invoke.side_effect=kw["command"]
            buttons[kw["text"]]=result
            return result
        with TemporaryDirectory() as tmp,patch("app.ttk.Label"), \
                patch("app.ttk.Combobox",return_value=menu),patch("app.ttk.Button",side_effect=make_button), \
                patch("app.messagebox.askyesno",side_effect=[False,True]),patch("app.messagebox.showinfo"), \
                patch("app.simpledialog.askstring",return_value="18,25") as input_size, \
                patch("app.filedialog.askdirectory",return_value=tmp) as choose:
            App.show_pdf_caption_items(state,[entry],2)
            button,=(b for k,b in buttons.items() if k.startswith("Salvar"))
            button.configure.assert_called_with(text="Informar espessura e salvar revisão (.skp)")
            button.invoke()
            input_size.assert_not_called()
            choose.assert_not_called()
            button.invoke()
            path,=Path(tmp).glob("*.skp")
            model=SkpFile.open(str(path)).parse()
            self.assertEqual(len({i.ref_idx for i in model.root.instances}),4)
            for part,top in zip(model.root.instances,(114.3,457.2,800.1,1143),strict=True):
                xyz=tuple(round(n*25.4,5) for n in part.matrix[9:12])
                self.assertEqual(xyz,(9.525,25.4,round(top-18.25,5)))
                definition=model.definitions[part.ref_idx]
                self.assertIn("espessura informada",definition.name)
                for axis,expected in zip("xyz",(603.25,298.45,18.25),strict=True):
                    coords=[getattr(v,axis) for v in definition.vertices.values()]
                    self.assertAlmostEqual((max(coords)-min(coords))*25.4,expected,places=5)
            state.analysis_revision+=1
            button.invoke()
            choose.assert_called_once()
