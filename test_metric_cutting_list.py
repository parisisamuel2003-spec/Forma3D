import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import fitz

from app import App
from metric_cutting_list import extract
from vision import analyze, load_reference


@unittest.skipUnless(os.environ.get("FORMA3D_QA_RYOBI"), "requires public Ryobi PDF")
class MetricCuttingList(unittest.TestCase):
    def test_real_rows_units_and_quantities_not_inherited(self):
        with fitz.open(os.environ["FORMA3D_QA_RYOBI"]) as doc:
            p = doc[1]
            rows = extract(p,p.get_text())
            self.assertEqual(len(rows),7)
            self.assertEqual([r["quantity"] for r in rows],[2,2,1,4,1,1,2])
            self.assertEqual([r["thickness_mm"] for r in rows],[25,25,25,25,6,25,None])
            self.assertEqual(rows[3]["flat_mm"],(748,385))
            self.assertEqual(rows[-1]["flat_mm"],(420,105))
            for p in (doc[0],doc[2],doc[3]):
                self.assertFalse(extract(p,p.get_text()))

    def test_refuses_table_without_explicit_units_or_with_duplicated_names(self):
        with fitz.open(os.environ["FORMA3D_QA_RYOBI"]) as doc:
            p = doc[1]
            table = p.find_tables().tables[0]
            original = table.extract()
            for row,col,value in [(0,2,"Size h x w"), (0,2,"Size h x w (cm)"),
                                  (3,0,"Sides"), (1,3,"")]:
                rows = [r[:] for r in original]
                rows[row][col] = value
                with self.subTest(value=value),patch.object(table,"extract",return_value=rows), \
                        patch.object(p,"find_tables",return_value=SimpleNamespace(tables=[table])):
                    self.assertFalse(extract(p,p.get_text()))

    def test_import_and_export_only_one_raw_panel_for_review(self):
        from openskp import SkpFile
        im,text,_ = load_reference(os.environ["FORMA3D_QA_RYOBI"],page=1)
        with patch("vision._chat",side_effect=AssertionError("should not call AI")):
            result = analyze(im,text,"")
        self.assertEqual(result["pieces"],[])
        items = result["pdf_caption_items"]
        self.assertEqual(len(items),7)
        self.assertIsNone(items[-1]["draft"])
        self.assertIn("4 un.",items[3]["note"])
        app = SimpleNamespace(busy=False,ai_session={},visual_draft=None,error=Mock())
        with TemporaryDirectory() as folder, patch("app.messagebox.askyesno",return_value=True), \
                patch("app.messagebox.showinfo"), \
                patch("app.filedialog.askdirectory",return_value=folder) as ask:
            App.export_reference_volume(app)
            ask.assert_not_called()
            app.error.reset_mock()
            app.visual_draft = items[3]["draft"]
            App.export_reference_volume(app)
            app.error.assert_not_called()
            path, = Path(folder).glob("*.skp")
            self.assertIn("NAO_FABRICAR",path.name)
            model = SkpFile.open(str(path)).parse()
            part, = model.root.instances
            verts = list(model.definitions[part.ref_idx].vertices.values())
            for axis,dim in zip("xyz",(748,385,25)):
                v = [getattr(vertex,axis) for vertex in verts]
                self.assertAlmostEqual((max(v)-min(v))*25.4,dim,places=5)
