import os
import unittest
from unittest.mock import patch

import fitz

from native_plan_elevation_review import read_envelope


class PlanElevationReview(unittest.TestCase):
    plan = (100,90,150,280)
    view = (240,90,440,280)

    def page(self, marker_number="1", view_detail="1", points=((182,185),(194,197),(194,173)),
             units="COTAS EM METROS", duplicate_view=False):
        doc = fitz.open()
        p = doc.new_page()
        p.insert_text((91,300),"DETALHE 1: PLANTA BAIXA",fontsize=8)
        p.insert_text((243,300),f"DETALHE {view_detail}: VISTA 1",fontsize=8)
        p.insert_text((100,400),units,fontsize=8)
        if duplicate_view:
            p.insert_text((243,315),"DETALHE 1: VISTA 1",fontsize=8)
        p.draw_polyline(points, color=(0,0,0), width=.6, closePath=True)
        p.insert_text((188,188),marker_number,fontsize=8)
        return doc

    def fake_read(self,page,scope,horizontal=False):
        if horizontal:
            return [{"printed": "0.50", "contour": self.plan}]
        return [{"printed": "1.74", "contour": self.plan}, {"printed": "1.97", "contour": self.view}]

    def test_explicit_matching_marker_and_detail(self):
        with self.page() as doc, patch("native_plan_elevation_review.read", self.fake_read):
            entry, = read_envelope(doc[0])
        self.assertEqual(entry["kind"],"envelope_review")
        self.assertEqual(entry["size_mm"],(1740,500,1970))

    def test_refuses_disagreement_or_ambiguity(self):
        for opts in [{"marker_number":"2"},{"view_detail":"2"},{"duplicate_view":True},
                     {"units":"COTAS EM MILIMETROS"},{"points":((194,185),(182,197),(182,173))}]:
            with self.subTest(opts=opts), self.page(**opts) as doc, patch("native_plan_elevation_review.read", self.fake_read):
                self.assertFalse(read_envelope(doc[0]))

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_RIONOVO"), "requires public Rio Novo PDF")
    def test_original_rio_novo(self):
        with fitz.open(os.environ["FORMA3D_QA_RIONOVO"]) as doc:
            entry, = read_envelope(doc[13])
            self.assertEqual(entry["size_mm"],(1740,500,1970))
            self.assertEqual(entry["printed"],("1.74","0.50","1.97"))
            self.assertFalse(read_envelope(doc[12]))
            self.assertFalse(read_envelope(doc[14]))
