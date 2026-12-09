import unittest

from cabinet_projection_merge import reconcile


class ProjectionMergeTests(unittest.TestCase):
    def input(self):
        parts={'P1':('Prateleira','z'),'L1':('Lateral','x')}
        views={'frente':{'P1':{'x':(18,502),'z':(310,325)},'L1':{'x':(0,18),'z':(0,635)}},
               'planta':{'P1':{'x':(18,502),'y':(22,330)},'L1':{'x':(0,18),'y':(0,350)}},
               'corte':{'P1':{'y':(22,330),'z':(310,325)},'L1':{'y':(0,350),'z':(0,635)}}}
        return parts,views

    def test_parts_can_touch_but_not_overlap(self):
        p,v=self.input()
        r=reconcile(p,v)
        self.assertEqual(r['model']['pieces'][0]['size_mm'],[484,308,15])
        self.assertEqual(r['model']['pieces'][0]['origin_mm'],[18,22,310])
        v['frente']['L1']['x']=v['planta']['L1']['x']=(0,19)
        self.assertIn('sobrepoem',reconcile(p,v)['conflicts'][0])

    def test_one_missing_thickness(self):
        p,v=self.input()
        for view in ('frente','corte'):
            v[view]['P1']['z']=(310,None)
        r=reconcile(p,v)
        self.assertIsNone(r['model'])
        self.assertEqual([q[:2] for q in r['pending']],[('P1','z')])
        self.assertIsNotNone(reconcile(p,v,{('P1','z'):'15,0'})['model'])

    def test_different_endpoint_across_views_blocks_export(self):
        p,v=self.input()
        v['planta']['L1']['x']=(0,17)
        self.assertIn('conflitantes',reconcile(p,v)['conflicts'][0])

    def test_missing_view_id_and_unrecognized_normal_block(self):
        p,v=self.input()
        del v['corte']['P1']
        self.assertTrue(reconcile(p,v)['conflicts'])
        p,v=self.input()
        p['P1']=('Prateleira','q')
        self.assertTrue(reconcile(p,v)['conflicts'])

    def test_answer_cannot_override_a_verified_dimension(self):
        p,v=self.input()
        self.assertTrue(reconcile(p,v,{('P1','z'):16})['conflicts'])
