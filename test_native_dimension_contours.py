import os
import unittest

import fitz

from native_dimension_contours import attach
from native_dimension_lines import extract


class DimensionContours(unittest.TestCase):
    def synthetic(self, *, right="near", adjacent=False, duplicate_guide=False, scope=None):
        ink = (.60, .14, .07)
        with fitz.open() as doc:
            page = doc.new_page(width=180, height=120)
            for x in (40, 120):
                page.draw_circle(fitz.Point(x, 60), 1, color=ink)
                page.draw_line((x, 52), (x, 59), color=ink)
            page.draw_line((41, 60), (119, 60), color=ink)
            page.insert_text((76, 59), "17", fontsize=7, color=ink)
            page.draw_line((40, 32), (40, 49))
            if right == "near":
                page.draw_line((120, 32), (120, 49))
            elif right == "far":
                page.draw_line((120, 20), (120, 44))
            elif right == "colored":
                page.draw_line((120, 32), (120, 49), color=(.06, .22, .65))
            if adjacent:
                page.draw_line((120.25, 32), (120.25, 49))
            if duplicate_guide:
                page.draw_line((120, 51), (120, 59), color=ink)
            region = scope if scope is not None else page.rect
            dims = extract(page, page.rect)
            return attach(page, region, dims)

    def test_both_strokes_corroborated(self):
        self.assertEqual([(r.dimension.printed, r.left_x, r.right_x) for r in self.synthetic()],
                         [("17", 40, 120)])

    def test_missing_stroke(self):
        self.assertEqual(self.synthetic(right="missing"), [])

    def test_rejects_far_stroke(self):
        self.assertEqual(self.synthetic(right="far"), [])

    def test_rejects_colored_stroke(self):
        self.assertEqual(self.synthetic(right="colored"), [])

    def test_rejects_two_near_verticals(self):
        self.assertEqual(self.synthetic(adjacent=True), [])

    def test_rejects_conflicting_guides(self):
        self.assertEqual(self.synthetic(duplicate_guide=True), [])

    def test_no_proof_from_adjacent_region(self):
        self.assertEqual(self.synthetic(scope=fitz.Rect(35, 45, 100, 80)), [])

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_ARIPUANA"), "requires public source PDF")
    def test_real_two_offsets_share_one_drawn_contour(self):
        with fitz.open(os.environ["FORMA3D_QA_ARIPUANA"]) as doc:
            page, scope = doc[19], fitz.Rect(1130, 1220, 1210, 1368)
            rows = attach(page, scope, extract(page, scope))
        self.assertEqual([row.dimension.printed for row in rows], ["3", "7"])
        self.assertEqual(rows[0].right_x, rows[1].left_x)
        self.assertLess(rows[0].left_x, rows[0].right_x)
        self.assertLess(rows[1].left_x, rows[1].right_x)
        self.assertNotEqual(rows[0].dimension.ordinate, rows[1].dimension.ordinate)


if __name__ == "__main__":
    unittest.main()
