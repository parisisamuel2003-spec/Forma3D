import copy
import unittest
from positioned_shelf_review import apply,check
from cabinet_shelf_anchors import build

class PositionedReviewTests(unittest.TestCase):
    def setUp(self):
        self.proof={'checked_height_mm':380,'vertical_position':{'z_mm':380,'views':['corte a','corte b']},
                    'depth_mm':410,'thickness_mm':18}
        self.entry={'shelf':self.proof,'cabinet_extents':(525,800,740)}
        self.draft=build(self.proof,'744',525,800)

    def test_origin_fuses_inputs_and_verified_depth(self):
        result=apply(self.entry,self.draft,'2,8 cm','65 mm')
        self.assertEqual(result['model']['pieces'][0]['origin_mm'],[28,65,380])
        self.assertTrue(check(result['model']))

    def test_bad_or_missing_distances_are_not_defaulted(self):
        for a,b in [('',65),(28,''),(0,65),(28,0),(-5,65),(100,65),(28,116),(28,'65;90')]:
            self.assertIsNone(apply(self.entry,self.draft,a,b))

    def test_fails_without_corroborated_height_or_matching_shelf(self):
        other=copy.deepcopy(self.entry)
        other['shelf']['vertical_position']['views']=['corte a']
        self.assertIsNone(apply(other,self.draft,28,65))
        self.draft['model']['pieces'][0]['size_mm'][1]=415
        self.draft['model']['overall_mm'][1]=415
        self.assertIsNone(apply(self.entry,self.draft,28,65))

    def test_export_validation_disallows_extra_parts(self):
        model=apply(self.entry,self.draft,28,65)['model']
        model['pieces'].append(model['pieces'][0])
        self.assertFalse(check(model))
