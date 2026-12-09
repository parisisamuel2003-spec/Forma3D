import os
import unittest

import fitz

from native_dimension_lines import extract


class HorizontalDimensions(unittest.TestCase):
    def synthetic(self, *, label="17", bridge=True, second_guide=True, neutral=False,
                  irrelevant=False, scope=None, duplicate=False):
        ink = (0, 0, 0) if neutral else (.60, .14, .07)
        with fitz.open() as doc:
            p = doc.new_page(width=180, height=150)
            for x in (40, 120):
                p.draw_circle(fitz.Point(x, 60), 1, color=ink, fill=ink)
            if bridge:
                p.draw_line((41, 60), (119, 60), color=ink)
            p.draw_line((40, 52), (40, 59), color=ink)
            if second_guide:
                p.draw_line((120, 52), (120, 59), color=ink)
            p.insert_text((76, 59), label, fontsize=7, color=ink)
            if duplicate:
                p.insert_text((76, 56), "26", fontsize=7, color=ink)
            if irrelevant:
                p.insert_text((68, 78), "99", fontsize=7, color=ink)
            return extract(p, scope or p.rect)

    def test_reads_label_not_vector_distance(self):
        rows = self.synthetic(label="23,5", irrelevant=True)
        self.assertEqual([(r.printed, r.left, r.right) for r in rows], [("23,5", 40, 120)])

    def test_refuses_unbridged_dots(self):
        self.assertEqual(self.synthetic(bridge=False), [])

    def test_requires_both_guides(self):
        self.assertEqual(self.synthetic(second_guide=False), [])

    def test_refuses_competing_labels(self):
        self.assertEqual(self.synthetic(duplicate=True), [])

    def test_refuses_neutral_strokes(self):
        self.assertEqual(self.synthetic(neutral=True), [])

    def test_no_read_across_crop_boundary(self):
        self.assertEqual(self.synthetic(scope=fitz.Rect(36, 15, 100, 100)), [])

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_ARIPUANA"), "requires public source PDF")
    def test_public_two_independent_offsets(self):
        with fitz.open(os.environ["FORMA3D_QA_ARIPUANA"]) as d:
            rows = extract(d[19], fitz.Rect(1130, 1220, 1210, 1368))
        self.assertEqual([r.printed for r in rows], ["3", "7"])
        self.assertAlmostEqual(rows[0].right, rows[1].left, delta=.35)
        self.assertNotEqual(rows[0].ordinate, rows[1].ordinate)


if __name__ == "__main__":
    unittest.main()
