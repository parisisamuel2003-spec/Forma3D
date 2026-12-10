from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from openskp import SkpFile

from drawer_face_frame_review import assemble, save

# Kreg / Woodshop Diaries, DIY Cane Door Linen Cabinet, pp.3,17–20.
# Thickness of a nominal 1x3 is not printed; 3/4" is supplied for QA only.
QA = dict(drawer=dict(side=('3/4"','12"','7"'),ends=('3/4"','12 1/4"','7"'),
                      floor=('1/4"','12"','13 3/4"'),box=('13 3/4"','12"','7"'),
                      joints="ends_between_sides",floor_attachment="full_face_under"),
          stile_width='2 1/2"', frame_height='8 3/8"', rail_length='10 1/4"',
          rail_height='2 1/2"', left_overlay='3/4"',right_overlay='3/4"',
          top_overlay='1/2"', placement="face_flush_against_box")


class DrawerFaceFrameReview(unittest.TestCase):
    def test_nominal_stock_does_not_supply_thickness(self):
        with TemporaryDirectory() as dest:
            self.assertEqual(len(assemble(**QA)["questions"]),1)
            with self.assertRaisesRegex(ValueError,"espessura real"):
                save(dest,**QA)
            self.assertFalse(list(Path(dest).glob("*.skp")))

    def test_geometry_requires_overlay_closure_and_face_contact(self):
        for change in (dict(left_overlay='5/8"'),dict(rail_length='10"'),
                       dict(top_overlay='3"'),dict(placement="unconfirmed"),
                       dict(thickness='1x3')):
            with TemporaryDirectory() as dest,self.subTest(change=change):
                with self.assertRaises(ValueError):
                    save(dest,**((QA|dict(thickness='3/4"'))|change))
                self.assertFalse(list(Path(dest).glob("*.skp")))

    def test_frame_against_box_no_overlap_and_skp_keeps_nine_parts(self):
        import itertools
        model=assemble(**QA,thickness='3/4"')
        self.assertEqual(model["overall_mm"],[387.35,323.85,212.725])
        left,right,lower,upper=model["pieces"][-4:]
        self.assertEqual(left["origin_mm"],[-19.05,-19.05,-15.875])
        self.assertEqual(right["size_mm"],[63.5,19.05,212.725])
        self.assertEqual(lower["size_mm"],[260.35,19.05,63.5])
        self.assertEqual(upper["origin_mm"],[44.45,-19.05,133.35])
        for a,b in itertools.combinations(model["pieces"],2):
            self.assertTrue(any(x+s<=y+1e-9 or y+t<=x+1e-9 for x,s,y,t in
                zip(a["origin_mm"],a["size_mm"],b["origin_mm"],b["size_mm"])))
        with TemporaryDirectory() as dest:
            f=save(dest,**QA,thickness='3/4"')
            parsed=SkpFile.open(str(f)).parse()
        instances=parsed.root.instances
        self.assertEqual(len(instances),9)
        self.assertEqual(len({i.ref_idx for i in instances}),9)
        for inst,part in zip(instances,model["pieces"]):
            normalized=[x+d for x,d in zip(part["origin_mm"],(19.05,19.05,15.875))]
            for actual,expected in zip(inst.matrix[9:12],normalized):
                self.assertAlmostEqual(actual*25.4,expected,places=6)
            definition=parsed.definitions[inst.ref_idx]
            self.assertEqual(len(definition.faces),6)
            for axis,dim in zip("xyz",part["size_mm"]):
                coords=[getattr(v,axis) for v in definition.vertices.values()]
                self.assertAlmostEqual((max(coords)-min(coords))*25.4,dim,places=6)
