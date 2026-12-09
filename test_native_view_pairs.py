import os
import unittest

import fitz

from native_view_pairs import extract


class CodedViewPairs(unittest.TestCase):
    def read(self, *titles, rotation=0):
        with fitz.open() as doc:
            p = doc.new_page()
            for i, title in enumerate(titles):
                p.insert_text((25, 60 + i * 28), title, fontsize=10)
            p.set_rotation(rotation)
            return extract(p)

    def test_match_only_same_code(self):
        pairs = self.read("B.I 02 Marcenaria - Vista Frontal",
                          "B.I. 02 - Corte Transversal",
                          "B.I 04 Marcenaria - Vista Frontal")
        self.assertEqual([p["code"] for p in pairs], ["B.I 02"])
        self.assertEqual(set(pairs[0]), {"code", "front", "section"})
        self.assertTrue(all(0 < q < 1 for q in pairs[0]["front"]["bounds"]))

    def test_two_distinct_valid_pairs(self):
        pairs = self.read("M.D 03 - Vista Frontal", "M.D 03 - Corte Transversal",
                          "M.D 04 - Vista Frontal", "M.D 04 - Corte Transversal")
        self.assertEqual([p["code"] for p in pairs], ["M.D 03", "M.D 04"])

    def test_refuse_duplicate(self):
        self.assertEqual(self.read("B.I 02 - Vista Frontal",
                                   "B.I 02 - Vista Frontal", "B.I 02 - Corte Transversal"), [])

    def test_refuse_numbered_variants(self):
        self.assertEqual(self.read("B.I 02 - Vista Frontal 1",
                                   "B.I 02 - Corte Transversal - Vista 1"), [])

    def test_refuse_adjacent_codes(self):
        self.assertEqual(self.read("B.I 02 - Vista Frontal", "B.I 03 - Corte Transversal"), [])

    def test_refuse_uncoded(self):
        self.assertEqual(self.read("Vista Frontal", "Corte Transversal", "Gaveteiro"), [])

    def test_refuse_rotated(self):
        self.assertEqual(self.read("B.I 02 - Vista Frontal",
                                   "B.I 02 - Corte Transversal", rotation=90), [])

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_ARIPUANA"), "requires public source PDF")
    def test_public_aripuana(self):
        with fitz.open(os.environ["FORMA3D_QA_ARIPUANA"]) as doc:
            pairs = extract(doc[19])
        self.assertEqual([p["code"] for p in pairs], ["B.I 02"])
        front, section = pairs[0]["front"], pairs[0]["section"]
        self.assertIn("Vista Frontal", front["caption"])
        self.assertIn("Corte Transversal", section["caption"])
        self.assertLess(front["bounds"][2], section["bounds"][0])


if __name__ == "__main__":
    unittest.main()
