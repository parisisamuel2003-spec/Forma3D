import itertools
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import fitz
from openskp import SkpFile

from drawer_box_review import assemble, save
from drawer_raster_measurements import inspect

SIZES = {"box_mm":(288,359,120),"side_mm":(18,359,120),
         "back_mm":(252,18,120),"bottom_mm":(252,341,18)}


class DrawerBoxReview(unittest.TestCase):
    def test_no_default_for_topology_or_elevation(self):
        with TemporaryDirectory() as dest:
            for args in ({}, {"topology_confirmed":True}, {"bottom_offset_mm":0},
                         *({"topology_confirmed":True, "bottom_offset_mm":x}
                           for x in (True, float("nan"), -1, 102, "0"))):
                with self.subTest(args=args),self.assertRaises(ValueError):
                    save(dest,SIZES,**args)
            self.assertFalse(list(Path(dest).glob("*.skp")))
            self.assertEqual(len(assemble(SIZES,topology_confirmed=True)["questions"]),1)

    def test_contradictory_cut_does_not_squeeze_into_box(self):
        with self.assertRaises(ValueError):
            assemble(SIZES|{"bottom_mm":(252,342,18)},topology_confirmed=True,bottom_offset_mm=0)

    def test_no_overlapping_solids_when_bottom_is_recessed(self):
        placed=assemble(SIZES,topology_confirmed=True,bottom_offset_mm=10)["pieces"]
        self.assertEqual(placed[-1]["origin_mm"],[18,0,10])
        for a,b in itertools.combinations(placed,2):
            self.assertTrue(any(x+s<=y or y+t<=x for x,s,y,t in
                zip(a["origin_mm"],a["size_mm"],b["origin_mm"],b["size_mm"])))

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_STUDIO") and shutil.which("tesseract"),
                         "requires public Studio 1202 PDF and local OCR")
    def test_four_editable_skp_parts_from_public_document_and_explicit_test_input(self):
        with fitz.open(os.environ["FORMA3D_QA_STUDIO"]) as doc:
            evidence=inspect(doc,os.environ.get("FORMA3D_TESSDATA"))
        self.assertIsNotNone(evidence)
        # Topology visually reviewed on p.3; 0 mm is a test input, not a PDF reading.
        with TemporaryDirectory() as dest:
            path=save(dest,evidence,topology_confirmed=True,bottom_offset_mm=0)
            model=SkpFile.open(str(path)).parse()
        self.assertEqual(len(model.root.instances),4)
        expected=(((0,0,0),(18,359,120)),((270,0,0),(18,359,120)),
                  ((18,341,0),(252,18,120)),((18,0,0),(252,341,18)))
        self.assertEqual(len({i.ref_idx for i in model.root.instances}),4)
        for i,(origin,size) in zip(model.root.instances,expected):
            self.assertEqual(tuple(round(n*25.4,5) for n in i.matrix[9:12]),origin)
            part=model.definitions[i.ref_idx]
            self.assertEqual(len(part.faces),6)
            self.assertIn("NAO FABRICAR",part.name)
            for axis,dim in zip("xyz",size):
                values=[getattr(v,axis) for v in part.vertices.values()]
                self.assertAlmostEqual((max(values)-min(values))*25.4,dim,places=5)
