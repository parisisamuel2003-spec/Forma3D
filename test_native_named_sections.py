import os
import unittest

import fitz

from native_named_sections import extract


class NamedSections(unittest.TestCase):
    def read(self, *titles, page_rotation=0, text_rotation=0):
        with fitz.open() as doc:
            p = doc.new_page()
            for i, title in enumerate(titles):
                p.insert_text((25 + 15 * i, 180 + 25 * i), title, fontsize=9, rotate=text_rotation)
            p.set_rotation(page_rotation)
            return extract(p)

    def test_keeps_distinct_cut_labels(self):
        groups = self.read("DET_03-A - VISTA FRONTAL", "DET_03-A - CORTE C-C",
                           "DET_03-A - CORTE AA", "DET_03-A - CORTE BB")
        self.assertEqual([c["label"] for c in groups[0]["sections"]], ["AA", "BB", "CC"])

    def test_refuses_different_suffix(self):
        self.assertEqual(self.read("DET_03-A - VISTA FRONTAL", "DET_03-B - CORTE AA"), [])

    def test_refuses_duplicate_section(self):
        self.assertEqual(self.read("DET_03-A - VISTA FRONTAL", "DET_03-A - CORTE AA",
                                   "DET_03-A - CORTE A-A"), [])

    def test_refuses_two_front_states(self):
        self.assertEqual(self.read("DET_03-A - VISTA FRONTAL",
                                   "DET_03-A - VISTA FRONTAL (ABERTA)", "DET_03-A - CORTE AA"), [])

    def test_refuses_mixed_letters_and_uncoded(self):
        self.assertEqual(self.read("DET_03-A - VISTA FRONTAL", "DET_03-A - CORTE AB", "CORTE AA"), [])

    def test_metadata_rotation_normalizes_display_coordinates(self):
        titles = ("DET_03-A - VISTA FRONTAL", "DET_03-A - CORTE AA")
        self.assertFalse(self.read(*titles, page_rotation=270))
        result = self.read(*titles, page_rotation=270, text_rotation=270)
        self.assertEqual(len(result), 1)
        x0, y0, x1, y1 = result[0]["front"]["bounds"]
        self.assertTrue(0 < x0 < x1 < 1 and 0 < y0 < y1 < 1)
        self.assertGreater(x1 - x0, y1 - y0)

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_GRAMADO"), "requires public Gramado PDF")
    def test_real_estante_separate_sheets_same_detail(self):
        with fitz.open(os.environ["FORMA3D_QA_GRAMADO"]) as doc:
            p76, p77 = extract(doc[75]), extract(doc[76])
            for expected_page, groups in [(75, p76), (76, p77)]:
                self.assertEqual([g["code"] for g in groups], ["DET_03-A"])
                self.assertEqual(groups[0]["page_index"], expected_page)
                self.assertEqual([s["label"] for s in groups[0]["sections"]], ["AA", "BB", "CC"])
                aa, bb, cc = groups[0]["sections"]
                front = groups[0]["front"]
                self.assertLess(front["bounds"][2], aa["bounds"][0])
                self.assertLess(front["bounds"][3], bb["bounds"][1])
                self.assertLess(aa["bounds"][3], cc["bounds"][1])
            self.assertNotEqual(p76[0]["front"]["bounds"], p77[0]["front"]["bounds"])
            self.assertFalse(extract(doc[77]))

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_PORTO"), "requires public Porto PDF")
    def test_real_uncoded_porto(self):
        with fitz.open(os.environ["FORMA3D_QA_PORTO"]) as doc:
            self.assertFalse(extract(doc[72]))
