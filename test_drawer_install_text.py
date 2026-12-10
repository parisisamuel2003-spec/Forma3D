from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import fitz

from drawer_install_text import read_pdf
from placed_drawer_review import assemble
from test_placed_drawer_review import QA

STEP = '''7. Install drawer boxes
Confirm the drawer boxes are set back 3/4" from the front of the front trim
(1" back from the front of the legs).
Choose slides that require 1/2" clearance on each side.
The drawer boxes should be 1/4" up from the bottom of the drawer opening,
leaving 3/4" clearance on the top.
'''


def sample(*texts):
    with TemporaryDirectory() as d, fitz.open() as doc:
        file = Path(d) / "generated-test.pdf"
        for text in texts:
            doc.new_page().insert_text((40, 45), text, fontsize=9)
        doc.save(file)
        return read_pdf(file)


class DrawerInstallTextTests(unittest.TestCase):
    def test_extract_from_native_pdf_and_cross_check_external_dimensions(self):
        facts = sample('Cover', STEP, 'Unrelated notes')
        self.assertEqual(facts["source_page"], 2)
        fields = ["relative_box_y", "box_y", "slide_gap", "box_z", "box_headroom"]
        self.assertEqual(facts["values"], {key: QA[key] for key in fields})
        self.assertEqual(len(facts["evidence"]), 3)
        self.assertFalse(facts["technical_export_allowed"])
        pieces = assemble(**(QA | facts["values"]))["pieces"]
        self.assertEqual(pieces[0]["origin_mm"], [12.7,25.4,6.35])

    def test_slide_lead_or_approximation_never_becomes_box_setback(self):
        for text in (STEP.replace("drawer boxes are set", "slides are set"),
                     STEP.replace('3/4" from', 'about 3/4" from'),
                     STEP.replace('1" back', '1/2" back'),
                     STEP.replace('1/2" clearance', '1/3" clearance')):
            with self.subTest(text=text):
                self.assertIsNone(sample(text))

    def test_do_not_borrow_across_pages_or_accept_duplicate_step(self):
        top, bottom = STEP.split("The drawer boxes should")
        self.assertIsNone(sample(top, "The drawer boxes should" + bottom))
        self.assertIsNone(sample(STEP, STEP.replace('1/2" clearance', '3/8" clearance')))

    def test_numeric_agreement_checked_against_independent_geometry(self):
        facts = sample(STEP.replace('1" back', '1 1/4" back'))
        with self.assertRaises(ValueError):
            assemble(**(QA | facts["values"]))
