import itertools
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import fitz
from openskp import SkpFile

from pine_bookcase_review import assemble, save

PDF = os.getenv("FORMA3D_QA_PINE")


@unittest.skipUnless(PDF, "requires the original public pine bookcase PDF")
class PineBookcaseReviewTests(unittest.TestCase):
    def test_original_document_to_eight_positioned_editable_parts(self):
        m = assemble(PDF)
        self.assertEqual(m["overall_mm"], [609.6,241.3,1016])
        self.assertEqual(m["source_pages"], dict(cuts=3,overall=1,levels=6,gaps=2,
                         kick=11,back=7,front=5,back_view=7))
        self.assertFalse(m["technical_export_allowed"])
        self.assertIn("espessura nominal", m["warnings"][0])
        self.assertEqual(len(m["pieces"]), 8)
        for a,b in itertools.combinations(m["pieces"],2):
            self.assertTrue(any(x+dx<=y+1e-8 or y+dy<=x+1e-8
                                for x,dx,y,dy in zip(a["origin_mm"],a["size_mm"],
                                                     b["origin_mm"],b["size_mm"])))
        expected = [
            ((0,0,0),(19.05,234.95,1016)), ((590.55,0,0),(19.05,234.95,1016)),
            ((19.05,0,88.9),(571.5,234.95,19.05)), ((19.05,0,425.45),(571.5,234.95,19.05)),
            ((19.05,0,711.2),(571.5,234.95,19.05)), ((19.05,0,996.95),(571.5,234.95,19.05)),
            ((19.05,12.7,0),(571.5,19.05,88.9)), ((3.175,234.95,88.9),(603.25,6.35,923.925))]
        with TemporaryDirectory() as d:
            skp = SkpFile.open(str(save(PDF,d))).parse()
        self.assertEqual(len(skp.root.instances),8)
        self.assertEqual(len({i.ref_idx for i in skp.root.instances}),8)
        for inst,(origin,size) in zip(skp.root.instances,expected):
            self.assertEqual(tuple(round(n*25.4,5) for n in inst.matrix[9:12]),origin)
            part=skp.definitions[inst.ref_idx]
            self.assertIn("NAO FABRICAR",part.name)
            for axis,dim in zip("xyz",size):
                coords=[getattr(v,axis) for v in part.vertices.values()]
                self.assertAlmostEqual((max(coords)-min(coords))*25.4,dim,places=5)

    def test_contradiction_or_missing_dimensions_never_writes_skp(self):
        from pine_bookcase_review import _text
        for page, original, replacement in ((5,"16-3/4, 28","17-3/4, 28"),
                                             (4,"case is 24 in. wide","case is 25 in. wide"),
                                             (6,"36-3/8 in. it covers","36-1/8 in. it covers"),
                                             (10,"1/2 in. back from","8 in. back from")):
            def variant(p):
                text=_text(p)
                if p.number==page:
                    self.assertIn(original,text)
                    return text.replace(original,replacement,1)
                return text
            with self.subTest(page=page), TemporaryDirectory() as d,                     patch("pine_bookcase_review._text",side_effect=variant):
                with self.assertRaises(ValueError):
                    save(PDF,d)
                self.assertFalse(list(Path(d).iterdir()))
        with TemporaryDirectory() as d, fitz.open(PDF) as src, fitz.open() as dest:
            altered=Path(d)/"missing-page.pdf"
            dest.insert_pdf(src)
            dest.delete_page(5)
            dest.save(altered)
            with self.assertRaises(ValueError):
                save(altered,d)
            self.assertFalse(list(Path(d).glob("*.skp")))
