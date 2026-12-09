import os
import unittest
from unittest.mock import patch

import fitz

from native_linked_shelf_review import read_linked
from native_plan_elevation_review import _text, read_envelope


@unittest.skipUnless(os.environ.get("FORMA3D_QA_RIONOVO"), "requires public Rio Novo PDF")
class LinkedShelves(unittest.TestCase):
    def test_refuses_changed_or_duplicated_cut_caption_or_missing_marker(self):
        with fitz.open(os.environ["FORMA3D_QA_RIONOVO"]) as doc:
            p = doc[13]
            envelope, = read_envelope(p)
            self.assertEqual(len(read_linked(p,envelope)),2)
            labels = list(_text(p))
            caption, = [r for s,r in labels if s == "DETALHE 1: CORTE BB"]
            for variant in (
                [("DETALHE 2: CORTE BB" if r == caption else s,r) for s,r in labels],
                labels+[("DETALHE 1: CORTE BB",caption+fitz.Rect(0,20,0,20))],
                [(s,r) for s,r in labels if not (s == "B" and r.x0 > 450)],
            ):
                with self.subTest(variant_size=len(variant)), \
                        patch("native_linked_shelf_review._text", return_value=variant):
                    self.assertFalse(read_linked(p,envelope))

    def test_refuses_cut_marker_pair_without_crossing_stroke(self):
        with fitz.open(os.environ["FORMA3D_QA_RIONOVO"]) as doc:
            p = doc[13]
            envelope, = read_envelope(p)
            original = p.get_drawings()
            paths = [d for d in original if not (d["rect"].width > 70
                         and 243 < d["rect"].y0 <= d["rect"].y1 < 244)]
            self.assertLess(len(paths),len(original))
            with patch.object(p,"get_drawings",return_value=paths):
                self.assertFalse(read_linked(p,envelope))
