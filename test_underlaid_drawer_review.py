import itertools
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from openskp import SkpFile

from underlaid_drawer_review import assemble, save

# Kreg / Woodshop Diaries, Workbench with Drawer, cut list p.3 and step 7
# on p.10. Independently specified full-width/full-depth bottom added below.
QA = dict(side=('3/4"','16"','4"'),ends=('3/4"','21 1/2"','4"'),
          floor=('1/4"','16"','23"'),box=('23"','16"','4"'),
          joints="ends_between_sides",floor_attachment="full_face_under")


class UnderlaidDrawerReview(unittest.TestCase):
    def test_full_envelope_and_contact_without_overlapping_interior(self):
        model=assemble(**QA)
        self.assertEqual(model["overall_mm"],[584.2,406.4,107.95])
        for a,b in itertools.combinations(model["pieces"],2):
            self.assertTrue(any(x+s<=y+1e-9 or y+t<=x+1e-9 for x,s,y,t in
                zip(a["origin_mm"],a["size_mm"],b["origin_mm"],b["size_mm"])))
        bottom=model["pieces"][-1]
        self.assertTrue(all(p["origin_mm"][2]==bottom["size_mm"][2]
                            for p in model["pieces"][:-1]))

    def test_mismatched_or_misplaced_parts_never_export(self):
        for change in (dict(floor=('1/4"','16"','22 7/8"')),
                       dict(box=('23"','16"','4 1/4"')),
                       dict(ends=('3/4"','23"','4"')),
                       dict(joints="ends_over_sides"),dict(floor_attachment="groove")):
            with TemporaryDirectory() as dest,self.subTest(change=change):
                with self.assertRaises(ValueError):
                    save(dest,**(QA|change))
                self.assertFalse(list(Path(dest).glob("*.skp")))

    def test_skp_five_separate_solids_and_their_positions(self):
        with TemporaryDirectory() as dest:
            f=save(dest,**QA)
            model=SkpFile.open(str(f)).parse()
        expected=[((0,0,6.35),(19.05,406.4,101.6)),
                  ((565.15,0,6.35),(19.05,406.4,101.6)),
                  ((19.05,0,6.35),(546.1,19.05,101.6)),
                  ((19.05,387.35,6.35),(546.1,19.05,101.6)),
                  ((0,0,0),(584.2,406.4,6.35))]
        self.assertEqual(len(model.root.instances),len(expected))
        self.assertEqual(len({i.ref_idx for i in model.root.instances}),5)
        for inst,(origin,size) in zip(model.root.instances,expected):
            self.assertEqual(tuple(round(n*25.4,5) for n in inst.matrix[9:12]),origin)
            part=model.definitions[inst.ref_idx]
            self.assertIn("NAO FABRICAR",part.name)
            self.assertEqual(len(part.faces),6)
            for axis,dim in zip("xyz",size):
                vals=[getattr(v,axis) for v in part.vertices.values()]
                self.assertAlmostEqual((max(vals)-min(vals))*25.4,dim,places=5)
