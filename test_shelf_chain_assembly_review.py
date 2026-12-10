from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from shelf_chain_assembly_review import assemble, inches, save

# Manually verified transcription of printed labels in the publisher's public
# Baton Rouge bookcase PDF; p.3 list, pp.4-5 orthographic views, pp.7/9 details.
# With the overall body front as y=0, p.5 identifies the front setback.
QA = dict(body=('24"','10 1/2"','47 1/4"'), side_thick='3/4"',clear_width='22 1/2"',
          blanks=('23"','10"','3/4"'), lowest_top='4"',lowest_under='3 1/4"',
          rises=('11"','10"','10"'), upper_gap='10"',side_insertion='1/4"',
          front_setback='1/4"',rear_gap='1/4"',slot_run='9 3/4"')


class ShelfChainAssemblyReview(unittest.TestCase):
    def test_positions_and_profile_from_independent_printed_chains(self):
        p = assemble(**QA)["pieces"]
        self.assertEqual(len(p),4)
        self.assertEqual([x["origin_mm"] for x in p],
                         [[12.7,6.35,z] for z in (82.55,381.,654.05,927.1)])
        self.assertEqual(p[0]["size_mm"],[584.2,254.,19.05])
        self.assertEqual(p[0]["profile"]["points_mm"][:4],
                         [[6.35,0.],[577.85,0.],[577.85,6.35],[584.2,6.35]])

    def test_rejects_reading_errors_and_inconsistent_chains(self):
        for invalid in ('1/0"', '2/2"', '3/7"', '2 3/2"', '24', '1,50'):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                inches(invalid)
        for changes in (dict(front_setback='3/8"'),dict(upper_gap='9 1/4"'),
                        dict(clear_width='23"'),dict(lowest_under='4"'),
                        dict(rises=('11"','10"')),dict(slot_run='10"')):
            with self.subTest(changes=changes), TemporaryDirectory() as dest:
                with self.assertRaises(ValueError):
                    save(dest,**(QA|changes))
                self.assertFalse(list(Path(dest).glob("*.skp")))

    def test_skp_keeps_four_editable_machined_profiles_and_body_offsets(self):
        from openskp import SkpFile

        with TemporaryDirectory() as dest:
            a = save(dest,**QA)
            first_bytes = a.read_bytes()
            self.assertNotEqual(save(dest,**QA),a)
            self.assertEqual(a.read_bytes(),first_bytes)
            model = SkpFile.open(str(a)).parse()
            self.assertEqual(len(model.root.instances),4)
            self.assertEqual(len({i.ref_idx for i in model.root.instances}),4)
            for inst,z in zip(model.root.instances,(82.55,381.,654.05,927.1)):
                for actual,expected in zip(inst.matrix[9:12],(12.7,6.35,z)):
                    self.assertAlmostEqual(actual*25.4,expected,places=6)
                part = model.definitions[inst.ref_idx]
                self.assertIn("NAO FABRICAR",part.name)
                self.assertEqual(len(part.faces),10)
                self.assertEqual(len(part.vertices),16)
                verts = list(part.vertices.values())
                for axis,dim in zip("xyz",(584.2,254.,19.05)):
                    coords = [getattr(v,axis) for v in verts]
                    self.assertAlmostEqual((max(coords)-min(coords))*25.4,dim,places=6)
                front = {round(v.x*25.4,5) for v in verts if abs(v.y)<1e-6}
                self.assertEqual(front,{6.35,577.85})
