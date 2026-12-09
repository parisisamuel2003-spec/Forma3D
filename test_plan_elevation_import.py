import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from app import App
from cabinet_shelf_anchors import build
from reference_skp import reference_box
from vision import analyze, load_reference


@unittest.skipUnless(os.environ.get("FORMA3D_QA_RIONOVO"), "requires public Rio Novo PDF")
class PlanElevationImport(unittest.TestCase):
    def test_real_pdf_to_review_skp_and_no_technical_export(self):
        from openskp import SkpFile

        im, text, count = load_reference(os.environ["FORMA3D_QA_RIONOVO"], page=13)
        with patch("vision._chat", side_effect=AssertionError("must not call AI")):
            result = analyze(im,text,"")
        item, first_shelf, second_shelf = result["pdf_caption_items"]
        self.assertNotEqual(first_shelf["focus"],second_shelf["focus"])
        self.assertGreaterEqual(count,14)
        self.assertEqual(result["pieces"],[])
        self.assertEqual(result["overall_mm"],[])
        self.assertIn("Não serve para fabricação",item["note"])
        self.assertEqual(reference_box(item["draft"]),("volume",(1740,500,1970)))

        app_state = SimpleNamespace(busy=False,ai_session={},visual_draft=item["draft"],error=Mock())
        with TemporaryDirectory() as folder, \
                patch("app.messagebox.askyesno", return_value=True) as ask, \
                patch("app.messagebox.showinfo"), \
                patch("app.filedialog.askdirectory", return_value=folder) as choose:
            App.export(app_state)
            choose.assert_not_called()
            app_state.error.assert_called_once_with("A prévia parcial não pode ser exportada como modelo técnico.")
            app_state.error.reset_mock()
            App.export_reference_volume(app_state)
            app_state.error.assert_not_called()
            self.assertIn("não serve para fabricação",ask.call_args.args[1])
            path, = Path(folder).glob("*.skp")
            self.assertIn("NAO_FABRICAR",path.name)
            model = SkpFile.open(str(path)).parse()
            instance, = model.root.instances
            part = model.definitions[instance.ref_idx]
            self.assertIn("NAO FABRICAR",part.name)
            self.assertEqual(len(part.faces),6)
            vertices = list(part.vertices.values())
            for axis, size in zip("xyz",(1740,500,1970)):
                values = [getattr(v,axis) for v in vertices]
                self.assertAlmostEqual((max(values)-min(values))*25.4,size,places=5)
            before = path.read_bytes()
            App.export_reference_volume(app_state)
            self.assertEqual(len(list(Path(folder).glob("*.skp"))),2)
            self.assertEqual(path.read_bytes(),before)

    def test_shelves_require_confirmed_width_for_editable_review_files(self):
        from openskp import SkpFile

        im, text, _ = load_reference(os.environ["FORMA3D_QA_RIONOVO"], page=13)
        with patch("vision._chat", side_effect=AssertionError("must not call AI")):
            _, *shelves = analyze(im,text,"")["pdf_caption_items"]
        self.assertEqual(len(shelves),2)
        app_state = SimpleNamespace(busy=False,ai_session={},visual_draft=None,error=Mock())
        with TemporaryDirectory() as folder, \
                patch("app.messagebox.askyesno", return_value=True), \
                patch("app.messagebox.showinfo"), \
                patch("app.filedialog.askdirectory", return_value=folder) as choose:
            for index,item in enumerate(shelves):
                width = 518+index  # simulated user answers; not measured on the PDF
                self.assertIsNone(item["draft"])
                evidence = item["shelf"]
                self.assertEqual(evidence["cut_views"],["corte bb"])
                self.assertIsNone(evidence["width_mm"])
                extents = item["cabinet_extents"][:2]
                self.assertIsNone(build(evidence,"",*extents))
                app_state.visual_draft = item["draft"]
                App.export_reference_volume(app_state)
                choose.assert_not_called()
                app_state.error.reset_mock()
                app_state.visual_draft = build(evidence,str(width),*extents)
                self.assertEqual(reference_box(app_state.visual_draft),("chapa",(width,440,30)))
                before = set(Path(folder).glob("*.skp"))
                App.export_reference_volume(app_state)
                app_state.error.assert_not_called()
                path, = set(Path(folder).glob("*.skp"))-before
                model = SkpFile.open(str(path)).parse()
                instance, = model.root.instances
                part = model.definitions[instance.ref_idx]
                for axis,size in zip("xyz",(width,440,30)):
                    values = [getattr(v,axis) for v in part.vertices.values()]
                    self.assertAlmostEqual((max(values)-min(values))*25.4,size,places=5)
                choose.reset_mock()
