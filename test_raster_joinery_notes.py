from fractions import Fraction
import os
from pathlib import Path
import shutil
import unittest

import fitz

from raster_joinery_notes import assembly_labels, consensus, read
from shelf_chain_assembly_review import assemble
from test_shelf_chain_assembly_review import QA


def example(front='1/4"', slot='9 3/4"', rabbet='1/4" x 1/4"', title='SIDE VIEW'):
    return (f'1/4" D x 3/4" W x {slot} L Dados\n'
            f'Front Edge of Shelves Setback {front}\n'
            f'{rabbet} Rabbet for Back\n3/8" Baseboard Setback\n{title}')


class RasterJoineryNotes(unittest.TestCase):
    def test_refuses_competing_number_and_does_not_copy_plinth_recess(self):
        good = example()
        self.assertEqual(consensus([good]),{})
        self.assertEqual(consensus([example(title="FRONT VIEW")]*4),{})
        front = consensus([good,good,example(front='3/8"')])
        self.assertNotIn("front_setback",front)
        self.assertIn("dado",front)
        self.assertNotIn("front_setback",consensus([example(front="1/4'")]*4))
        self.assertNotIn("dado",consensus([example(slot='9999 3/4"')]*4))

    def test_refuses_to_apply_ambiguously_oriented_or_conflicting_notes(self):
        self.assertEqual(assembly_labels(consensus([example(rabbet='1/8" x 1/4"')]*2),'3/4"'),{})
        self.assertEqual(assembly_labels(consensus([example()]*2),'5/8"'),{})
        self.assertEqual(assembly_labels({},'3/4"'),{})

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_BATON") and shutil.which("tesseract"),"needs PDF and Tesseract")
    def test_publisher_side_view_reads_four_inputs_without_manual_crop(self):
        path = os.environ["FORMA3D_QA_BATON"]
        tess = os.environ.get("FORMA3D_TESSDATA")
        with fitz.open(path) as doc:
            notes = read(doc[4],Path(tess) if tess else None)
            self.assertEqual(notes["front_setback"],(Fraction(1,4),))
            self.assertEqual(notes["dado"],(Fraction(1,4),Fraction(3,4),Fraction(39,4)))
            self.assertEqual(notes["back_rabbet"],(Fraction(1,4),Fraction(1,4)))
            for index in (2,3,5):
                self.assertEqual(read(doc[index],Path(tess) if tess else None),{})
        labels = assembly_labels(notes,QA["blanks"][2])
        self.assertEqual(len(labels),4)
        self.assertEqual(assemble(**(QA|labels)),assemble(**QA))
