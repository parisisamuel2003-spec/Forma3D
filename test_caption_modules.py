from unittest import TestCase
from caption_modules import inspect,draft
from reference_skp import reference_box

class CatalogModules(TestCase):
 def test_shelf_counts_require_axis_order(self):
    result=inspect('02 Estantes: 1,34m x 2,05m x 0,51m com MDF Branco 29mm',{},(),[0,0,1,1])
    self.assertEqual(len(result),1)
    self.assertIsNone(result[0]['draft'])
    self.assertTrue(result[0]['scope_required'])
    self.assertEqual(draft('estante',result[0]['axis_order_mm'],'lap','conjunto')['reference_scope'],'conjunto')
    vals=result[0]['axis_order_mm']
    self.assertIsNone(draft('estante',vals,'LAP'))
    self.assertIsNone(draft('estante',vals,'llp'))
    self.assertEqual(reference_box(draft('estante',vals,'lap')),('estante',(1340,510,2050)))
    self.assertEqual(reference_box(draft('estante',vals,'lpa')),('estante',(1340,2050,510)))
 def test_explicit_mixed_unit_shelf(self):
    result=inspect('Estante: 98cm x 0,44m x 1,65m (LPA)',{},(),[0,0,1,1])
    self.assertEqual(reference_box(result[0]['draft']),('estante',(980,440,1650)))
 def test_wardrobe_retains_separate_ordered_groups(self):
    result=inspect('Armario: 2,14m x 2,60m x 0,52 / 3,41m x 2,50m x 0,49m (LAP), 17 portas',{},(),[0,0,1,1])
    self.assertEqual([reference_box(x['draft'])[1] for x in result],[(2140,520,2600),(3410,490,2500)])
    self.assertTrue(all('separadamente' in x['note'] for x in result))
    self.assertEqual([x['draft']['reference_section'] for x in result],[1,2])
 def test_units_conflict_and_alternatives_refused(self):
    for s in ('Armario: 214cm x 2,60m x 0,52 / 3,41m x 2,50m x 0,49m (LAP)',
              'Armario: 2,14m x 2,60m x 0,52 ou 3,41m x 2,50m x 0,49m (LAP)',
              'Armario: 2,14m x 2,60m x 0,52m (LLP)',
              'Armario: 2,14m x 2,60m x 0,52m (LAP) exemplo',
              'Armario: 2,14m x 2,60m x 0,52m / 3,0m x 2,0m'):
        self.assertEqual(inspect(s,{},(),[0,0,1,1]),[],s)

