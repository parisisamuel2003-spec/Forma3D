import itertools
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from openskp import SkpFile
from recessed_face_review import assemble, save

# Hertoolbelt / Kreg Classic 3 Drawer Nightstand, cut list p.4
# and independent front-view size + recess + back alignment on p.15.
QA=dict(overall=('19 3/8"','3/4"','6 5/8"'),rail=('19 3/8"','3/4"','1 1/2"'),
        stile=('1 1/2"','3/4"','3 5/8"'),panel=('16 3/8"','1/2"','3 5/8"'),
        recess='1/4"',topology="full_width_rails",back_flush=True)


class RecessedFaceReview(unittest.TestCase):
    def test_closure_prevents_overlap_on_three_axes(self):
        m=assemble(**QA)
        self.assertEqual(m["overall_mm"],[492.125,19.05,168.275])
        for a,b in itertools.combinations(m["pieces"],2):
            self.assertTrue(any(x+s<=y+1e-9 or y+t<=x+1e-9 for x,s,y,t in
                zip(a["origin_mm"],a["size_mm"],b["origin_mm"],b["size_mm"])))

    def test_refuses_mirrored_recess_wrong_axes_and_wrong_topology(self):
        for change in (dict(recess='1/8"'),dict(topology='full_height_stiles'),
                       dict(back_flush=False),dict(stile=('1 1/2"','3/4"','6 5/8"')),
                       dict(panel=('3 5/8"','1/2"','16 3/8"'))):
            with TemporaryDirectory() as dest,self.subTest(change=change):
                with self.assertRaises(ValueError):
                    save(dest,**(QA|change))
                self.assertFalse(list(Path(dest).glob('*.skp')))

    def test_skp_preserves_five_editable_parts_and_front_recess(self):
        expected=[((0,0,0),(492.125,19.05,38.1)),
                  ((0,0,130.175),(492.125,19.05,38.1)),
                  ((0,0,38.1),(38.1,19.05,92.075)),
                  ((454.025,0,38.1),(38.1,19.05,92.075)),
                  ((38.1,6.35,38.1),(415.925,12.7,92.075))]
        with TemporaryDirectory() as dest:
            p=save(dest,**QA)
            m=SkpFile.open(str(p)).parse()
        self.assertEqual(len(m.root.instances),5)
        self.assertEqual(len({i.ref_idx for i in m.root.instances}),5)
        for i,(origin,size) in zip(m.root.instances,expected):
            self.assertEqual(tuple(round(v*25.4,6) for v in i.matrix[9:12]),origin)
            part=m.definitions[i.ref_idx]
            self.assertIn("NAO FABRICAR",part.name)
            self.assertEqual(len(part.faces),6)
            for axis,depth in zip("xyz",size):
                vals=[getattr(v,axis) for v in part.vertices.values()]
                self.assertAlmostEqual((max(vals)-min(vals))*25.4,depth,places=6)
