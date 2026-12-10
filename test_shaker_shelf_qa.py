import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import fitz
from openskp import SkpFile
from shaker_shelf_qa import _spans, inspect, save

PDF = os.getenv("FORMA3D_QA_SHAKER")


@unittest.skipUnless(PDF, "requires published Shaker plan")
class ShakerShelfTests(unittest.TestCase):
    def test_original_pdf_dimensions_and_native_skp_transforms(self):
        with fitz.open(PDF) as doc:
            result = inspect(doc)
        self.assertEqual(result["source_pages"], [19,20,21])
        self.assertFalse(result["technical_export_allowed"])
        with TemporaryDirectory() as tmp:
            skp = SkpFile.open(str(save(PDF,tmp))).parse()
        self.assertEqual(len(skp.root.instances),2)
        self.assertEqual(len({i.ref_idx for i in skp.root.instances}),2)
        for inst,z in zip(skp.root.instances,(158.75,311.15),strict=True):
            self.assertEqual(tuple(round(c*25.4,5) for c in inst.matrix[9:12]),(12.7,0,z))
            part=skp.definitions[inst.ref_idx]
            self.assertIn("NAO FABRICAR",part.name)
            for axis,size in zip("xyz",(431.8,165.1,12.7),strict=True):
                positions=[getattr(v,axis) for v in part.vertices.values()]
                self.assertAlmostEqual((max(positions)-min(positions))*25.4,size)

    def test_translated_and_resized_views_still_read_with_changed_page_numbers(self):
        with fitz.open(PDF) as src, fitz.open() as doc:
            baseline=inspect(src)
            doc.new_page(width=810,height=960)
            for i,scale in zip(range(18,21),(.79,.87,.73),strict=True):
                page=doc.new_page(width=810,height=960)
                dx,dy=i*3,i*2
                page.show_pdf_page(fitz.Rect(dx,dy,dx+648*scale,dy+774*scale),src,i)
            result=inspect(doc)
        self.assertEqual(result["source_pages"],[2,3,4])
        self.assertEqual(result["pieces"],baseline["pieces"])

    def test_conflicting_native_label_does_not_pass_closed_chain(self):
        def changed(page,font):
            spans = _spans(page,font)
            if font=="Matthand":
                spans = [(('6ø"' if t=='5ø"' and r.y0>570 else t),r,sz)
                         for t,r,sz in spans]
            return spans
        with fitz.open(PDF) as doc, patch("shaker_shelf_qa._spans",side_effect=changed):
            with self.assertRaisesRegex(ValueError,"cadeia vertical"):
                inspect(doc)

    def test_one_missing_or_conflicting_label_blocks_output(self):
        for replacement in ("","6"):
            with self.subTest(replacement=replacement), TemporaryDirectory() as tmp:
                path=Path(tmp)/"altered.pdf"
                with fitz.open(PDF) as src, fitz.open() as doc:
                    doc.insert_pdf(src, from_page=18, to_page=20)
                    p=doc[2]
                    p.add_redact_annot(fitz.Rect(572,588,590,599))
                    p.apply_redactions(images=0,graphics=0)
                    if replacement:
                        p.insert_text((574,597),replacement+'"',fontsize=7)
                        self.assertIn(replacement+'"',p.get_text())
                    doc.save(path)
                with self.assertRaises(ValueError):
                    save(path,tmp)
                self.assertFalse(list(Path(tmp).glob("*.skp")))
