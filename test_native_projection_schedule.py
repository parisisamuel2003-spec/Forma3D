"""A three-view controlled schedule exercises the actual offline UI and SKP routes."""
import os
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import fitz

from app import App, caption_route
from engine import parse_geometry
import native_projection_schedule as schedule
from qa_cabinet_first import EXPECTED, make_pdf
import vision


def mutation(src,target,view,replace):
    """Recreate the visible labelled lines in a fresh PDF for diagnostic controls."""
    with fitz.open(src) as original,fitz.open() as out:
        for i,p in enumerate(original):
            words=p.get_text().splitlines()
            q=out.new_page(width=p.rect.width,height=p.rect.height)
            if i==view:
                words=replace(words)
            for j,line in enumerate(words):
                q.insert_text((32,40+j*21),line,fontsize=10)
        out.save(target)


class ScheduledCabinetTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.full=self.root/"completo.pdf"
        self.incomplete=self.root/"espessura-a-confirmar.pdf"
        make_pdf(self.full,False)
        make_pdf(self.incomplete,True)
        for method in ("_chat","_light_panel_read"):
            guard=patch.object(vision,method,side_effect=AssertionError("No Qwen fallback"))
            guard.start()
            self.addCleanup(guard.stop)

    def analyze(self,path,session=None):
        im,txt,_=vision.load_reference(path)
        self.assertTrue(caption_route(im))
        return im,txt,vision.analyze(im,txt,"",session=session)

    def model_equals_checklist(self,result):
        self.assertFalse(result["technical_export_allowed"])
        self.assertEqual(result["visual_draft"]["kind"],"measured_parts")
        spec,parts,questions,_=parse_geometry(result)
        self.assertEqual(questions,[])
        self.assertEqual([(tuple(p.xyz),tuple(p.size)) for p in parts],EXPECTED)
        self.assertEqual(result["overall_mm"],[746,481,862])
        self.assertEqual(result["source_pages"],{"frente":1,"planta":2,"corte":3})
        return spec,parts

    def test_full_schedule_creates_eight_pieces_even_with_light_mode_on(self):
        with patch.dict(os.environ,{"FORMA3D_LIGHT_PANEL":"1"}):
            _,_,result=self.analyze(self.full)
        self.model_equals_checklist(result)
        self.assertEqual(result["confirmed_thickness"],[])

    def test_exact_one_thickness_and_no_export_until_confirmed(self):
        ses={}
        im,txt,d=self.analyze(self.incomplete,ses)
        self.assertEqual(d["pieces"],[])
        self.assertEqual(d["questions"],["Espessura de Prateleira (P1), em mm?"])
        q,=d['questions']
        self.assertTrue(ses["raster_ai_pending"])
        fake=SimpleNamespace(busy=False,ai_session=ses,error=Mock())
        App.export(fake)
        fake.error.assert_called_once_with("Confirme as cotas pedidas antes de exportar.")
        for invalid in ("16 ou 20", "0", "485", "-5", "16 cm"):
            ses["reply_fields"]={q:invalid}
            d=vision.analyze(im,txt,"",session=ses)
            self.assertEqual(d["pieces"],[])
            self.assertTrue(ses["raster_ai_pending"])
        ses["reply_fields"]={q:"16,0 mm"}
        d=vision.analyze(im,txt,"",session=ses)
        self.model_equals_checklist(d)
        self.assertFalse(ses["raster_ai_pending"])
        self.assertEqual(d["confirmed_thickness"],[q])
        fresh,foo,_=vision.load_reference(self.full)
        with self.assertRaisesRegex(ValueError,"PDF original"):
            vision.analyze(fresh,foo,"",session=ses)

    def test_conflicting_endpoint_and_incomplete_position_never_export(self):
        ref=self.root/"conflito.pdf"
        mutation(self.full,ref,1,lambda rows:[s.replace("X 19 : 727","X 19 : 726",1) if s.startswith("T1") else s for s in rows])
        _,_,failure=self.analyze(ref)
        self.assertEqual(failure["pieces"],[])
        self.assertIn("conflitantes",failure["pdf_caption_items"][0]["note"])
        no_position=self.root/"posicao.pdf"
        first=self.root/"first-step.pdf"
        def mutate(rows):
            return [s.replace("Z 392 : 408","Z ? : ?",1) if s.startswith("P1") else s for s in rows]
        mutation(self.full,first,0,mutate)
        mutation(first,no_position,2,mutate)
        _,_,failure=self.analyze(no_position)
        self.assertEqual(failure["pieces"],[])
        self.assertEqual(failure["questions"],[])
        self.assertIn("intervalo Z de Prateleira",failure["pdf_caption_items"][0]["note"])

    def test_decimal_coordinates_and_reordered_pages_are_not_fixed_to_fixture(self):
        intermediate=self.root/"step.pdf"
        change=self.root/"changed-board.pdf"
        reordered=self.root/"reordered.pdf"
        def shelf(rows):
            return [s.replace("Z 392 : 408","Z 500,125 : 516,125",1) if s.startswith("P1") else s for s in rows]
        mutation(self.full,intermediate,0,shelf)
        mutation(intermediate,change,2,shelf)
        with fitz.open(change) as source,fitz.open() as out:
            for page in (2,0,1):
                out.insert_pdf(source,from_page=page,to_page=page)
            out.save(reordered)
        _,_,result=self.analyze(reordered)
        piece,=[p for p in result['pieces'] if p['name'].endswith('Prateleira')]
        self.assertEqual(piece['origin_mm'],[19,34,500.125])
        self.assertEqual(piece['size_mm'],[708,419,16])
        self.assertEqual(result['source_pages'],{'corte':1,'frente':2,'planta':3})

    def test_plain_armario_title_is_not_mistaken_for_an_ordinate_schedule(self):
        with fitz.open() as doc:
            p=doc.new_page()
            p.insert_text((40,60),"Armario Reto - Frente")
            p.insert_text((40,90),"Este e um desenho sem tabela de coordenadas.")
            self.assertIsNone(schedule.inspect(doc))

    def test_saved_project_keeps_review_status_and_origin_of_thickness(self):
        ses={}
        im,txt,result=self.analyze(self.incomplete,ses)
        q,=result["questions"]
        file=self.root/"revisao.json"
        fake=SimpleNamespace(ai_session=ses,error=Mock(),status=Mock())
        with patch("app.filedialog.asksaveasfilename") as choose:
            App.save_project(fake)
            choose.assert_not_called()
        ses["reply_fields"]={q:"16 mm"}
        result=vision.analyze(im,txt,"",session=ses)
        spec,parts=self.model_equals_checklist(result)
        fake=SimpleNamespace(ai_session=ses,visual_draft=result["visual_draft"],spec=spec,parts=parts,
                             preview_meta=None,status=Mock(),error=Mock(),
                             busy=False,analysis_revision=0,clear_project_reference=Mock(),clear_questions=Mock(),
                             confirm=Mock(),render=Mock(),note=Mock())
        with patch("app.filedialog.asksaveasfilename",return_value=str(file)):
            App.save_project(fake)
        saved=json.loads(file.read_text(encoding="utf-8"))
        self.assertTrue(saved["review_only"])
        self.assertEqual(saved["projection_trace"],dict(
            format="three_view_coordinates_mm_v1",pages={"frente":1,"planta":2,"corte":3},
            confirmed_thickness=[dict(part_id="P1",axis="z",mm=16.0)]))
        self.assertNotIn(str(self.root),file.read_text(encoding="utf-8"))
        with patch("app.filedialog.askopenfilename",return_value=str(file)):
            App.open_project(fake)
        fake.error.assert_not_called()
        fake.clear_project_reference.assert_called_once()
        fake.status.set.assert_called_with('Projeto aberto • 8 peça(s) • somente para revisão')
        self.assertEqual(fake.visual_draft["kind"],"measured_parts")
        self.assertEqual(fake.visual_draft["model"]["projection_trace"],saved["projection_trace"])
        self.assertEqual([(tuple(p.xyz),tuple(p.size)) for p in fake.parts],EXPECTED)

    def test_piece_skp_has_all_eight_components_at_the_expected_positions(self):
        try:
            from openskp import SkpFile
        except ImportError:
            self.skipTest("Requires OpenSKP to verify actual SKP geometry")
        _,_,d=self.analyze(self.full)
        spec,parts=self.model_equals_checklist(d)
        s=SimpleNamespace(busy=False,ai_session={},error=Mock(),status=Mock(),
                          visual_draft=d['visual_draft'],preview_meta=None,
                          format=Mock(),spec=spec,parts=parts)
        s.format.get.return_value="STL"
        with patch("app.filedialog.askdirectory") as folder:
            App.export(s)
            folder.assert_not_called()
        s.error.reset_mock()
        s.format.get.return_value="SKP moderno"
        with (patch("app.messagebox.askyesno",return_value=True) as yes,
              patch("app.filedialog.askdirectory",return_value=self.root),patch("app.messagebox.showinfo")):
            App.export(s)
        self.assertIn("não para fabricação",yes.call_args.args[1])
        s.error.assert_not_called()
        file,=self.root.glob("Forma3D_PREVIA*.skp")
        verify_skp(file)



@unittest.skipUnless(os.name=="nt" or os.environ.get("DISPLAY"),"requires a real Tk display")
class ScheduledCabinetTk(unittest.TestCase):
    def test_app_select_resume_and_export_the_anchored_thickness(self):
        class Sync:
            def __init__(self,target,daemon): self.target=target
            def start(self): self.target()
        with TemporaryDirectory() as root:
            root=Path(root)
            ref=root/"armario.pdf"
            make_pdf(ref,True)
            ui=App()
            try:
                with (patch.dict(os.environ,{"FORMA3D_LIGHT_PANEL":"1"}),
                      patch("app.filedialog.askopenfilename",return_value=str(ref)),
                      patch("app.threading.Thread",Sync),
                      patch("app.needs_setup",side_effect=AssertionError("no bootstrap")),
                      patch("vision._chat",side_effect=AssertionError("no Qwen")),
                      patch("vision._light_panel_read",side_effect=AssertionError("no Qwen")),
                      patch("app.messagebox.showerror") as error):
                    ui.select()
                    ui.update()
                    self.assertEqual(ui.parts,[])
                    question,=ui.answers
                    self.assertIn("Espessura de Prateleira",question)
                    ui.export_button.invoke()
                    error.assert_called_once()
                    error.reset_mock()
                    ui.answers[question].set("16 mm")
                    ui.resume_btn.invoke()
                    ui.update()
                    error.assert_not_called()
                    self.assertFalse(ui.ai_session["raster_ai_pending"])
                    self.assertEqual(ui.visual_draft["kind"],"measured_parts")
                    self.assertEqual([(tuple(p.xyz),tuple(p.size)) for p in ui.parts],EXPECTED)
                    ui.format.set("SKP moderno")
                    with (patch("app.messagebox.askyesno",return_value=True),
                          patch("app.filedialog.askdirectory",return_value=str(root)),
                          patch("app.messagebox.showinfo")):
                        ui.export_button.invoke()
                    error.assert_not_called()
                file,=root.glob("Forma3D_PREVIA*.skp")
                verify_skp(file)
            finally:
                ui.destroy()

def verify_skp(file):
    from openskp import SkpFile
    model=SkpFile.open(str(file)).parse()
    records=[]
    for component in model.root.instances:
        definition=model.definitions[component.ref_idx]
        matrix=component.matrix
        points=[tuple(25.4*matrix[12]*(v.x*matrix[i*3]+v.y*matrix[i*3+1]
                                      +v.z*matrix[i*3+2]+matrix[9+i])
                      for i in range(3)) for v in definition.vertices.values()]
        axes=list(zip(*points))
        low=tuple(round(min(a),3) for a in axes)
        sizes=tuple(round(max(a)-min(a),3) for a in axes)
        records.append((low,sizes))
        if len(definition.faces)!=6:
            raise AssertionError("Unexpected face count")
    if sorted(records)!=sorted(EXPECTED):
        raise AssertionError(records)
    return records


if __name__=="__main__":
    unittest.main()
