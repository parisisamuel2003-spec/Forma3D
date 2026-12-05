from unittest import TestCase
from technical_base import ENTRIES, analysis_context, compute, field_names, search

class TechnicalBase(TestCase):
    def test_offline_catalog_has_unique_records_and_sources(self):
        self.assertEqual(len(search()),len(ENTRIES))
        self.assertGreaterEqual(len(ENTRIES),25)
        self.assertEqual(len({e.key for e in ENTRIES}),len(ENTRIES))
        self.assertTrue(all(e.source and (not e.url or e.url.startswith('https://')) for e in ENTRIES))
        self.assertTrue(any(e.key=='arauco_melamina' for e in search('mdf arauco 18')))
        self.assertTrue(any(e.key=='vao_livre' for e in search('vao interno')))
        self.assertEqual(search("';DROP TABLE rules;--"),[])
    def test_van_subtracts_unequal_panel_thicknesses(self):
        self.assertEqual(compute('vao_livre',[1100,15,18]),1067)
        self.assertAlmostEqual(compute('colunas_iguais',[1100,18,18,18,3]),1028/3)
        self.assertEqual(compute('degraus_prateleira',[700,18,2]),664/3)
    def test_divergent_or_missing_dimensions_refused(self):
        for a in ([100,80,80],[100,18,None],[100,18],[float('nan'),18,18]):
            with self.assertRaises(ValueError):compute('vao_livre',a)
        for bad in (0,1.5,31):
            with self.assertRaises(ValueError):compute('porta_igual',[1100,0,0,2,bad])
        self.assertEqual(compute('porta_igual',[1100,0,0,2,2]),549)
    def test_movento_760h_766h_specific(self):
        self.assertEqual(field_names('movento_skw'),('Largura livre do armário',))
        self.assertEqual(compute('movento_skw',[500],'760H'),458)
        self.assertEqual(compute('movento_skl',[500],'766H'),490)
        for other in (None,'TANDEM','760','755H'):
            with self.assertRaises(ValueError):compute('movento_skw',[500],other)
    def test_catalog_constraints_are_not_defaults_to_ai(self):
        ordinary=analysis_context('gaveta, armário com duas portas')
        self.assertIn('Não escolhe a folga',ordinary)
        self.assertNotIn('LW − 42 mm',ordinary)
        self.assertIn('LW − 42 mm',analysis_context('gaveta com 760H'))
        self.assertNotIn('LW − 42 mm',analysis_context('gaveta com SKU 760H2'))
    def test_no_generic_equipment_clearance(self):
        self.assertEqual(compute('vao_equipamento',[600,5,9]),614)
        with self.assertRaises(ValueError):compute('vao_equipamento',[600])
