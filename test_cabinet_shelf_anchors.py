import unittest
from cabinet_shelf_anchors import build,MATERIAL

class ShelfAnchorTests(unittest.TestCase):
    def test_never_defaults_to_a_bay_or_cabinet_width(self):
        proof={'depth_mm':410,'thickness_mm':18}
        self.assertIsNone(build(proof,'',525,800))
        self.assertIsNone(build(proof,'800 mm',525,800))
        self.assertIsNone(build(proof,'750-1',525,800))
        self.assertEqual(build(proof,'74,4 cm',525,800)['model']['overall_mm'],[744,410,18])

    def test_door_or_technician_clearance_are_not_a_shelf_note(self):
        self.assertEqual(MATERIAL.findall('porta de correr de 40cm em mdf 18mm; vao de 75 cm'),[])
        self.assertEqual(MATERIAL.findall('prateleira removivel de 41cm em mdf 18mm cor argila'),[('41','cm','18','mm')])

    def test_shelf_must_fit_available_external_depth(self):
        self.assertIsNone(build({'depth_mm':530,'thickness_mm':18},'744 mm',525,800))
