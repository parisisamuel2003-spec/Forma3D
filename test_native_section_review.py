import os
import unittest
from unittest.mock import patch

import fitz

from native_section_review import review, section_scope
from native_view_pairs import extract


class SectionReview(unittest.TestCase):
    def synthetic(self, *, code="M.D 02", previous=True, right=True, neighbor_evidence=True):
        ink = (.60, .14, .07)
        with fitz.open() as doc:
            p = doc.new_page(width=900, height=600)
            titles = [(60, 435, "M.D 02 Vista Frontal"),
                      (380, 435, f"{code} Corte Transversal")]
            if right:
                titles.append((650, 435, "M.D 03 Vista Lateral"))
            if previous:
                titles.extend([(60, 190, "Vista Frontal"), (390, 190, "Vista Lateral")])
            for x, y, title in titles:
                p.insert_text((x, y), title, fontsize=10)
            for x, label in [(420, "19")] + ([(690, "99")] if neighbor_evidence else []):
                for xx in (x, x + 55):
                    p.draw_circle(fitz.Point(xx, 370), 1, color=ink)
                    p.draw_line((xx, 362), (xx, 369), color=ink)
                    p.draw_line((xx, 340), (xx, 359))
                p.draw_line((x + 1, 370), (x + 54, 370), color=ink)
                p.insert_text((x + 24, 369), label, fontsize=7, color=ink)
            with patch.object(p, "get_drawings", wraps=p.get_drawings) as drawing:
                return review(p), drawing.call_count

    def test_review_uses_one_pass_and_does_not_borrow_from_neighbor(self):
        rows, passes = self.synthetic()
        self.assertEqual(passes, 1)
        self.assertEqual([row["code"] for row in rows], ["M.D 02"])
        self.assertEqual([r.dimension.printed for r in rows[0]["readings"]], ["19"])

    def test_different_code_refused_before_opening_vectors(self):
        self.assertEqual(self.synthetic(code="M.D 01"), ([], 0))

    def test_missing_row_refused(self):
        self.assertEqual(self.synthetic(previous=False), ([], 0))

    def test_missing_column_refused(self):
        self.assertEqual(self.synthetic(right=False), ([], 0))

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_ARIPUANA"), "requires public project PDF")
    def test_full_public_page_without_crop_coordinates(self):
        with fitz.open(os.environ["FORMA3D_QA_ARIPUANA"]) as doc:
            rows = review(doc[19])
        self.assertEqual([row["code"] for row in rows], ["B.I 02"])
        self.assertEqual([r.dimension.printed for r in rows[0]["readings"]], ["3", "7"])

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_NONOAI"), "requires public negative PDF")
    def test_nonoai_without_shared_codes_does_not_cross_views(self):
        with fitz.open(os.environ["FORMA3D_QA_NONOAI"]) as doc:
            self.assertEqual(review(doc[9]), [])


if __name__ == "__main__":
    unittest.main()
