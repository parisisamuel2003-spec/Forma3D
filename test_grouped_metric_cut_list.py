import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import fitz

from app import App
from grouped_metric_cut_list import _lines, read
from vision import analyze, load_reference

# Independent transcription of the native list in the public Studio 1202 PDF.
EXPECTED = [
    ("corpo do gaveteiro","laterais",2,[664,450,18]),
    ("corpo do gaveteiro","base/topo",2,[450,350,18]),
    ("corpo do gaveteiro","fundo",1,[664,314,18]),
    ("corpo do gaveteiro","porta",1,[510,309,18]),
    ("gaveta","laterais",2,[359,120,18]),
    ("gaveta","traseira",1,[252,120,18]),
    ("gaveta","fundo",1,[252,341,18]),
    ("gaveta","frente",1,[309,146,18]),
]


@unittest.skipUnless(os.environ.get("FORMA3D_QA_STUDIO"),"requires public Studio 1202 PDF")
class GroupedMetricCutList(unittest.TestCase):
    def test_original_pdf_keeps_groups_and_rejects_hardware(self):
        with fitz.open(os.environ["FORMA3D_QA_STUDIO"]) as doc:
            observed = read(doc[0])
            self.assertEqual([(r["group"],r["role"],r["quantity"],r["size_mm"]) for r in observed],EXPECTED)
            self.assertEqual(sum(r["quantity"] for r in observed),11)
            self.assertTrue(all(r["page"]==1 and r["focus"][1]>r["thickness_focus"][3] for r in observed))
            for i in (1,2,3):
                self.assertFalse(read(doc[i]))

    def test_conflicting_groups_unknown_roles_and_unmarked_rows_are_refused(self):
        with fitz.open(os.environ["FORMA3D_QA_STUDIO"]) as doc:
            p = doc[0]
            lines = list(_lines(p))
            for old,new in [
                ("Gaveta (compensado de 18mm).","Gaveta (compensado)."),
                ("(traseira)","(fundo)"),
                ("(porta)","(corrediça)"),
                ("450 mm x 350 mm","450 mm x 35 cm"),
                ("Materiais extras.","Ferragens para avaliar"),
                ("2 peças de  450","1 peça de  450"),
            ]:
                with self.subTest(old=old):
                    changed = [(s.replace(old,new),r) for s,r in lines]
                    self.assertNotEqual(changed,lines)
                    with patch("grouped_metric_cut_list._lines",return_value=changed):
                        self.assertFalse(read(p))
            lines = [(s,r) for s,r in lines if not (s=="•" and 273<r.y0<275)]
            with patch("grouped_metric_cut_list._lines",return_value=lines):
                self.assertFalse(read(p))

    def test_group_specific_thickness_not_borrowed(self):
        with fitz.open(os.environ["FORMA3D_QA_STUDIO"]) as doc:
            p=doc[0]
            rows=[(s.replace("de 18mm","de 15mm") if s.startswith("Gaveta ") else s,r) for s,r in _lines(p)]
            with patch("grouped_metric_cut_list._lines",return_value=rows):
                self.assertEqual([i["size_mm"][-1] for i in read(p)],[18]*4+[15]*4)

    def test_pdf_import_to_eight_verified_raw_skps_not_an_assembly(self):
        from openskp import SkpFile
        im,text,_ = load_reference(os.environ["FORMA3D_QA_STUDIO"],page=0)
        with patch("vision._chat",side_effect=AssertionError("should not call AI")):
            result = analyze(im,text,"")
        self.assertEqual(result["pieces"],[])
        items = result["pdf_caption_items"]
        self.assertEqual(len(items),8)
        state = SimpleNamespace(busy=False,ai_session={},visual_draft=None,error=Mock())
        with TemporaryDirectory() as folder, patch("app.messagebox.askyesno",return_value=True), \
                patch("app.messagebox.showinfo"), \
                patch("app.filedialog.askdirectory",return_value=folder) as choose:
            for i,(row,item) in enumerate(zip(EXPECTED,items)):
                self.assertEqual(item["cut_list"]["quantity"],row[2])
                state.visual_draft = item["draft"]
                App.export(state)
                choose.assert_not_called()
                state.error.reset_mock()
                before = set(Path(folder).glob("*.skp"))
                App.export_reference_volume(state)
                state.error.assert_not_called()
                path, = set(Path(folder).glob("*.skp"))-before
                self.assertIn(f"Trecho_{i+1:02d}",path.name)
                self.assertIn("NAO_FABRICAR",path.name)
                model = SkpFile.open(str(path)).parse()
                instance, = model.root.instances
                part = model.definitions[instance.ref_idx]
                for ax,size in zip("xyz",row[-1]):
                    vals = [getattr(v,ax) for v in part.vertices.values()]
                    self.assertAlmostEqual((max(vals)-min(vals))*25.4,size,places=5)
                choose.reset_mock()
