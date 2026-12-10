import os
from pathlib import Path
import unittest
from unittest.mock import patch

import fitz

from drawer_raster_measurements import _pdf_words, entries


class EmbeddedDrawerImport(unittest.TestCase):
    def test_only_words_from_same_line_can_form_a_cota(self):
        words=[(3,4,5,6,"288",0,0,0),(6,4,8,6,"mm",0,0,1),
               (3,8,5,10,"120",0,1,0),(6,8,8,10,"mm",0,2,0),
               (3,12,12,15,"(377mm",0,3,0),(3,16,12,19,"235mmA",0,4,0)]
        self.assertEqual(_pdf_words(words,fitz.Rect(0,0,20,20)),
                         [(288,(.15,.2,.4,.3)),(377,(.15,.6,.6,.75))])

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_STUDIO"),"requires Studio 1202 PDF")
    def test_never_reuses_the_view_on_another_page_and_needs_language_data(self):
        with fitz.open(os.environ["FORMA3D_QA_STUDIO"]) as doc:
            with patch("drawer_raster_measurements._embedded_scan",side_effect=AssertionError):
                self.assertFalse(entries(doc,0,"."))
                self.assertFalse(entries(doc,2,"."))
                self.assertFalse(entries(doc,3,"."))

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_STUDIO") and os.environ.get("FORMA3D_TESSDATA")
                         and (Path(os.environ["FORMA3D_TESSDATA"])/"eng.traineddata").is_file(),
                         "requires original document and local language data")
    def test_public_pdf_shows_confirmed_cotas_without_command_or_assembly(self):
        from vision import load_reference,analyze
        with patch("drawer_raster_measurements.subprocess.run",side_effect=AssertionError), \
                patch("vision._chat",side_effect=AssertionError):
            image,text,_=load_reference(os.environ["FORMA3D_QA_STUDIO"],page=2)
            result=analyze(image,text,"")
        item,=result["pdf_caption_items"]
        self.assertFalse(result["pieces"])
        self.assertIsNone(item["draft"])
        evidence=item["drawer_measurements"]
        self.assertEqual(evidence["box_mm"],(288,359,120))
        self.assertEqual(evidence["depth_with_front_mm"],377)
        self.assertGreaterEqual(evidence["source_view"]["agreeing_passes"],2)
        self.assertEqual([evidence["source_view"]["page"],evidence["cut_list_page"]],[3,1])
        self.assertTrue(all(0<c<1 for c in item["focus"]))
