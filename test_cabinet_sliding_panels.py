import unittest
from cabinet_sliding_panels import DOOR,SPEC,entries
from reference_skp import reference_box

class SlidingPanelTests(unittest.TestCase):
    def test_requires_named_door_width_and_thickness_in_same_callout(self):
        self.assertEqual(DOOR.findall('vao de 75 cm; fechamento lateral em mdf 25mm'),[])
        self.assertEqual(DOOR.findall('porta de correr de 40cm em mdf 18mm'),[('40','cm','18','mm')])
        self.assertFalse(SPEC.search('porta de correr em mdf 18mm'))
        self.assertTrue(SPEC.search('duas portas de correr em mdf 18mm'))

    def test_no_guessed_units_or_bad_overall_envelope(self):
        p={'dims_mm':[400,18,637],'focus':None,'detail':'04'}
        self.assertEqual(entries(p,None,800,740),[])
        self.assertEqual(entries(p,'cm',800,740),[])
        self.assertEqual(entries(p,'m',300,740),[])
        self.assertEqual(entries(p,'m',800,600),[])

    def test_two_independent_panels_no_assembly_positions(self):
        p={'dims_mm':[400,18,637],'focus':None,'detail':'04'}
        rows=entries(p,'m',800,740)
        self.assertEqual(len(rows),2)
        self.assertNotEqual(rows[0]['draft']['reference_section'],rows[1]['draft']['reference_section'])
        self.assertEqual([reference_box(r['draft']) for r in rows],[('chapa',(400,18,637))]*2)
        self.assertTrue(all(r['draft']['model']['pieces'][0]['origin_mm']==[0,0,0] for r in rows))
