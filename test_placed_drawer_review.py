import itertools
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from openskp import SkpFile

from placed_drawer_review import assemble, save

# Public drawing: Houseful of Handmade/Kreg Wide 3 Drawer Nightstand, pp.4,7,9–12.
QA = dict(opening=('23"', '7 1/2"'), side=('1/2"', '12"', '6 1/2"'),
          ends=('1/2"', '21"', '6 1/2"'), floor=('21 3/8"', '11 3/8"', '1/4"'),
          groove=('1/4"', '1/4"', '1/4"'), slide_gap='1/2"', box_y='1"',
          trim_y='1/4"', relative_box_y='3/4"', box_z='1/4"', box_headroom='3/4"',
          face=('22 3/4"', '3/4"', '7 1/4"'), reveal='1/8"',
          joints="ends_between_sides", face_datum="flush_with_front_trim",
          groove_run="all_four_inside")


class PlacedDrawerReviewTests(unittest.TestCase):
    def test_nominal_floor_fit_is_range_not_a_guessed_position(self):
        out = assemble(**QA)
        self.assertEqual(out["floor_origin_range_mm"], {
            "x": [19.05, 22.225], "y": [31.75, 34.925], "z": [12.7, 12.7]})
        self.assertFalse(out["technical_export_allowed"])
        self.assertTrue(all("fundo" not in p["name"].lower() for p in out["pieces"]))
        for a, b in itertools.combinations(out["pieces"], 2):
            self.assertTrue(any(x + s <= y + 1e-9 or y + t <= x + 1e-9
                                for x, s, y, t in zip(a["origin_mm"], a["size_mm"],
                                                     b["origin_mm"], b["size_mm"])))

    def test_skp_preserves_opening_origins_and_five_definitions(self):
        with TemporaryDirectory() as dest:
            doc = SkpFile.open(str(save(dest, **QA))).parse()
        expected = [((12.7, 25.4, 6.35), (12.7, 304.8, 165.1)),
                    ((558.8, 25.4, 6.35), (12.7, 304.8, 165.1)),
                    ((25.4, 25.4, 6.35), (533.4, 12.7, 165.1)),
                    ((25.4, 317.5, 6.35), (533.4, 12.7, 165.1)),
                    ((3.175, 6.35, 3.175), (577.85, 19.05, 184.15))]
        self.assertEqual(len(doc.root.instances), 5)
        self.assertEqual(len({x.ref_idx for x in doc.root.instances}), 5)
        for inst, (origin, size) in zip(doc.root.instances, expected):
            self.assertEqual(tuple(round(n * 25.4, 5) for n in inst.matrix[9:12]), origin)
            part = doc.definitions[inst.ref_idx]
            self.assertIn("NAO FABRICAR", part.name)
            for a, length in zip("xyz", size):
                samples = [getattr(v, a) for v in part.vertices.values()]
                self.assertAlmostEqual((max(samples) - min(samples)) * 25.4, length, places=5)

    def test_small_opening_is_not_forced_into_large_opening(self):
        small = QA | dict(opening=('23"', '5 3/4"'), side=('1/2"', '12"', '4 3/4"'),
                          ends=('1/2"', '21"', '4 3/4"'), face=('22 3/4"', '3/4"', '5 1/2"'))
        self.assertEqual(assemble(**small)["pieces"][-1]["size_mm"][2], 139.7)

    def test_invalid_reference_or_fit_has_no_export(self):
        for change in (dict(box_y='3/4"'), dict(box_z='1/8"'), dict(slide_gap='3/8"'),
                       dict(groove=('1/2"', '1/4"', '1/4"')),
                       dict(floor=('20 7/8"', '11 3/8"', '1/4"')),
                       dict(floor=('21 3/8"', '11 3/8"', '3/8"')),
                       dict(face_datum="flush_with_front_legs")):
            with TemporaryDirectory() as dest, self.subTest(change=change):
                with self.assertRaises(ValueError):
                    save(dest, **(QA | change))
                self.assertFalse(list(Path(dest).iterdir()))
