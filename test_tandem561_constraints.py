import os
from types import SimpleNamespace
import unittest

import fitz

from tandem561_constraints import inspect, review


class TandemConstraintsTests(unittest.TestCase):
    def test_clear_width_and_tolerance_are_not_outer_width_or_origin(self):
        ev = {"model":"561H", "unit":"mm", "nominal_options_mm":(485,),
              "width_rule":{"subtract_mm":42, "tolerance_mm":(-1.5,0)},
              "length_rule":{"subtract_mm":10}}
        data = review(ev, opening_width_mm="500,0", nominal_runner_length_mm=485)
        self.assertEqual(data["drawer_clear_width_mm"], (456.5,458))
        self.assertEqual(data["drawer_length_mm"], 475)
        self.assertIsNone(data["drawer_outer_width_mm"])
        self.assertIsNone(data["inner_drawer_length_mm"])
        self.assertIsNone(data["box_origin_mm"])
        self.assertFalse(data["technical_export_allowed"])
        for kwargs in (dict(nominal_runner_length_mm=500),dict(opening_width_mm=42),
                       dict(opening_width_mm=float("nan")), dict(front_thickness_mm=False)):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                review(ev, **(dict(opening_width_mm=500,nominal_runner_length_mm=485)|kwargs))

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_BLUM"), "requires original public catalog")
    def test_original_catalog_uses_its_formula_and_rejects_adjacent_variant(self):
        with fitz.open(os.environ["FORMA3D_QA_BLUM"]) as doc:
            page = doc[32]
            ev = inspect(page)
            self.assertEqual(ev["page"], 33)
            self.assertEqual(ev["nominal_options_mm"], (260,285,310,335,360,385,410,435,460,485,510,535,560))
            self.assertEqual(set(ev["proof_boxes_pt"]), {"width","length","inner_length"})
            self.assertIsNone(inspect(doc[31]))
            self.assertIsNone(inspect(doc[33]))
            d = review(ev,opening_width_mm=500,nominal_runner_length_mm=485,front_thickness_mm=18)
            self.assertEqual(d["inner_drawer_length_mm"],493)
            blocks = page.get_text("blocks")
            modified = [(*b[:4], b[4].replace("–1.5","–2.0"), *b[5:]) if "SKW =" in b[4]
                        else b for b in blocks]
            wrong = SimpleNamespace(rotation=0,number=32,get_text=lambda _:modified)
            self.assertIsNone(inspect(wrong))
