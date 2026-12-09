import os
import unittest

import fitz

from native_text_height_contours import read


class TextHeightContour(unittest.TestCase):
    def fixture(self, gap=3, bottom_tick=True, second_border=False):
        doc = fitz.open()
        p = doc.new_page()
        blue = (.22,.22,.45)
        p.draw_rect((145, 70, 305, 294), color=(0,0,0), width=.5)
        if second_border:
            p.draw_rect((146, 70, 309, 294), color=(0,0,0), width=.5)
        p.draw_line((100,67),(100,297),color=blue,width=.72)
        for y in (70,294):
            p.draw_line((97,y),(145-gap,y),color=blue,width=.72)
            if y == 70 or bottom_tick:
                p.draw_line((97,y-3),(103,y+3),color=blue,width=.72)
        p.insert_text((97.3,185),"1.97",fontsize=5,rotate=90)
        return doc

    def test_matches_print_not_scaled_length(self):
        with self.fixture() as doc:
            mark, = read(doc[0], fitz.Rect(82,60,320,310))
            self.assertEqual(mark["printed"],"1.97")
            self.assertEqual(mark["contour"],(145,70,305,294))

    def test_disconnected_guide_keeps_unknown(self):
        with self.fixture(gap=9) as doc:
            self.assertFalse(read(doc[0],fitz.Rect(82,60,320,310)))

    def test_requires_two_ticks_and_unique_border(self):
        for options in [{"bottom_tick": False},{"second_border": True}]:
            with self.subTest(options=options), self.fixture(**options) as doc:
                self.assertFalse(read(doc[0],fitz.Rect(82,60,320,310)))

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_RIONOVO"), "requires public Rio Novo PDF")
    def test_real_cabinet_view_separates_governing_cota_from_intermediate_labels(self):
        with fitz.open(os.environ["FORMA3D_QA_RIONOVO"]) as doc:
            page = doc[13]
            mark, = read(page,fitz.Rect(548,60,827,303))
            self.assertIn(mark,read(page,page.rect))
            self.assertFalse(read(doc[12],doc[12].rect))
            self.assertFalse(read(doc[14],doc[14].rect))
            self.assertEqual(mark["printed"],"1.97")
            self.assertEqual(mark["contour"],(611.88,70.76,816.0,294.2))
            self.assertIn("COTAS EM METROS",page.get_text())
            self.assertFalse(read(page,fitz.Rect(548,60,780,303)))

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_RIONOVO"), "requires public Rio Novo PDF")
    def test_reads_plan_depth_but_not_internal_shelf_or_front_bays(self):
        with fitz.open(os.environ["FORMA3D_QA_RIONOVO"]) as doc:
            page = doc[13]
            mark, = read(page,page.rect,horizontal=True)
            self.assertEqual(mark, {"printed": "0.50", "axis_y": 55.64,
                                    "contour": (396.12,77.0,452.88,274.28)})
            vertical = read(page,page.rect)
            self.assertEqual([m["printed"] for m in vertical],["1.74","1.97"])
            self.assertEqual(vertical[0]["contour"],mark["contour"])
            self.assertNotEqual(vertical[1]["contour"],mark["contour"])
            # Excluding the far edge removes evidence even with the label visible.
            self.assertFalse(read(page,fitz.Rect(375,43,450,282),horizontal=True))
            self.assertFalse(read(doc[12],doc[12].rect,horizontal=True))
            self.assertFalse(read(doc[14],doc[14].rect,horizontal=True))
