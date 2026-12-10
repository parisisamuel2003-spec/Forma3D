import os
import unittest

import fitz

from drawer_install_text import read_pdf
from drawer_slide_note import _value, review_page

# Layout-sensitive QA uses the original public Benetil PDF, not a rewrite.
PDF = os.environ.get("FORMA3D_QA_BENETIL")
DATA = os.environ.get("FORMA3D_TESSDATA")


class DrawerSlideNoteTests(unittest.TestCase):
    def test_note_must_name_hardware_and_its_own_datum(self):
        template = "Fixar a corrediça na lateral com recuo de 5 mm em relação à frente da gaveta para acionar a trava da corrediça."
        self.assertEqual(_value(template), 5)
        for item in (template.replace("a corrediça na lateral", "a caixa no móvel"),
                     template.replace("à frente da gaveta", "à frente do móvel"),
                     template.replace("5 mm", "cerca de 5 mm"),
                     template.replace("5 mm", "5 cm"), template + " " + template):
            with self.subTest(item=item):
                self.assertIsNone(_value(item))

    @unittest.skipUnless(PDF and DATA, "Informe os caminhos da prancha pública e tessdata")
    def test_original_raster_page_reads_slide_not_drawer_position(self):
        self.assertIsNone(read_pdf(PDF))  # This exact original is raster.
        with fitz.open(PDF) as doc:
            note = review_page(doc[5], DATA)
            self.assertIsNotNone(note)
            self.assertEqual(note["page"], 6)
            self.assertEqual(note["slide_setback_from_drawer_front_mm"], 5)
            self.assertIsNone(note["box_setback_mm"])
            self.assertFalse(note["technical_export_allowed"])
            self.assertIsNone(review_page(doc[4], DATA))
            self.assertIsNone(review_page(doc[6], DATA))
