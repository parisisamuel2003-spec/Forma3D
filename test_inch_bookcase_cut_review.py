import os
from types import SimpleNamespace
import unittest

import fitz

from inch_bookcase_cut_review import _agree, inspect
from pine_bookcase_review import _inch, entries


class InchBookcaseCutReviewTests(unittest.TestCase):
    def test_metric_rounding_is_only_corroboration(self):
        vals=tuple(map(_inch,("31-1/4","11-1/2","60")))
        self.assertTrue(_agree(vals,("794","292","1524")))
        self.assertFalse(_agree(vals,("793","292","1524")))

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_TOOLS_BOOKCASE"), "requires Tools & Shop original")
    def test_second_real_plan_counts_all_parts_but_answers_no_assembly(self):
        with fitz.open(os.environ["FORMA3D_QA_TOOLS_BOOKCASE"]) as doc:
            self.assertFalse(entries(doc))  # Not coerced into the first bookcase app route.
            out=inspect(doc)
        self.assertEqual(out["outer_mm"], (793.75,292.1,1524.0))
        self.assertEqual(out["cut_page"],2)
        self.assertEqual(out["view_page"],3)
        self.assertEqual(sum(row["quantity"] for row in out["cut_rows"].values()),8)
        self.assertEqual(out["cut_rows"]["B"]["thickness_width_length_mm"], (19.05,285.75,755.65))
        self.assertEqual(out["pieces"],[])
        self.assertEqual(len(out["position_requirements"]),2)
        self.assertFalse(out["technical_export_allowed"])

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_TOOLS_BOOKCASE"), "requires Tools & Shop original")
    def test_wrong_metric_or_missing_view_is_rejected(self):
        with fitz.open(os.environ["FORMA3D_QA_TOOLS_BOOKCASE"]) as doc:
            with fitz.open() as short:
                short.insert_pdf(doc, from_page=0, to_page=1)
                self.assertIsNone(inspect(short))
            def fake_doc(old,new):
                class Stub(list):
                    needs_pass=False
                return Stub(SimpleNamespace(number=p.number,rotation=0,get_text=lambda _, bs=tuple(
                    (*b[:4],b[4].replace(old,new),*b[5:]) for b in p.get_text("blocks")):bs)
                    for p in doc)
            for old,new in (("19 x 286 x 756","19 x 286 x 758"),("29-3/4","29-1/0"),
                            ("Overall 31-1/4","Overall 32-1/4")):
                with self.subTest(old=old):
                    self.assertIsNone(inspect(fake_doc(old,new)))
