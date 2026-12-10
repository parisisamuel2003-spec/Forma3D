import os
import unittest
from dataclasses import replace
from unittest.mock import patch

import fitz

from native_tick_dimensions import extract
from raster_cota_edges import match_front


@unittest.skipUnless(os.environ.get("FORMA3D_QA_PORTO"), "requires public Porto Esperidião PDF")
class RasterCotaEdges(unittest.TestCase):
    def setUp(self):
        self.doc = fitz.open(os.environ["FORMA3D_QA_PORTO"])
        self.addCleanup(self.doc.close)
        self.page = self.doc[75]
        self.upper = fitz.Rect(1210,481,1320,520)
        self.middle = fitz.Rect(1210,654,1320,700)
        self.first_row = fitz.Rect(1221,544,1310,553)
        self.middle_row = fitz.Rect(1221,660,1310,670)

    def test_two_different_printed_depths_stay_on_distinct_shelf_edges(self):
        first = extract(self.page,self.upper)[-1]
        mid, = extract(self.page,self.middle)
        self.assertEqual(match_front(self.page,first,self.first_row).printed,"0,48")
        self.assertEqual(match_front(self.page,mid,self.middle_row).printed,"0,44")
        self.assertIsNone(match_front(self.page,first,self.middle_row))
        self.assertIsNone(match_front(self.page,mid,self.first_row))

    def test_guessed_or_missing_image_does_not_match(self):
        first = extract(self.page,self.upper)[-1]
        self.assertIsNone(match_front(self.page,replace(first,left=first.left+3),self.first_row))
        with patch("raster_cota_edges._raster",return_value=None):
            self.assertIsNone(match_front(self.page,first,self.first_row))

    def test_translated_layout_stays_associated(self):
        with fitz.open() as translated:
            off = (47,33,47,33)
            p = translated.new_page(width=self.page.rect.width+110,height=self.page.rect.height+100)
            p.show_pdf_page(self.page.rect+off,self.doc,75)
            match = match_front(p,extract(p,self.upper+off)[-1],self.first_row+off)
            self.assertEqual(match.printed,"0,48")
