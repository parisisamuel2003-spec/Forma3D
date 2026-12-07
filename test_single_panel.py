import unittest
from unittest.mock import patch
from PIL import Image
from engine import parse_geometry
from single_panel import explicit, weak_axes, model, Q
from vision import analyze

TITLE = 'PAINEL - uma chapa retangular'
EXPLICIT = TITLE+'\nLargura: 1233 mm\nProfundidade: 61,7 cm\nEspessura da chapa: 21 mm'
OCR = TITLE+'\n\n 1200 mm\noRN\nVISTA SUPERIOR\n\n18 mm\nVISTA FRONTAL\n366,119: 1200'
OBS = {'views':[], 'dimensions':[], 'components':[], 'uncertainties':[],
       'cabinet':{'kind':'other','chapa_mm':18},
       'visual_volume':{'largura_mm':1200,'altura_mm':600,'profundidade_mm':None}}

class SinglePanelTests(unittest.TestCase):
    def setUp(self):
        self.im=Image.new('RGB',(700,700),'white')
    def test_explicit_pdf_no_model(self):
        with patch('vision._chat',side_effect=AssertionError('loaded Qwen')), patch('vision.offline_ocr',return_value=''):
            output=analyze(self.im,EXPLICIT,'')
        _,parts,q,_=parse_geometry(output)
        self.assertFalse(q)
        self.assertEqual([p.size for p in parts],[(1233,617,21)])
    def test_ocr_explicit_no_model(self):
        with patch('vision._chat',side_effect=AssertionError('loaded Qwen')), patch('vision.offline_ocr',return_value=EXPLICIT):
            output=analyze(self.im,'','')
        self.assertEqual(output['overall_mm'],[1233,617,21])
    def test_sparse_replay_prompts_for_depth_once_then_finishes_without_model(self):
        session={}
        with patch('vision.offline_ocr',return_value=OCR), patch('vision._chat',side_effect=[OBS]) as model_chat:
            r=analyze(self.im,'','',session=session)
        self.assertEqual(model_chat.call_count,1)
        self.assertEqual(r['questions'],[Q])
        self.assertFalse(r['pieces'])
        with patch('vision._chat',side_effect=AssertionError('loaded Qwen on resume')):
            r=analyze(self.im,'',Q+': 60 cm',session=session)
        self.assertEqual(r['overall_mm'],[1200,600,18])
        self.assertEqual(parse_geometry(r)[1][0].size,(1200,600,18))
    def test_resume_input_as_typed_depth(self):
        r=analyze(self.im,'','',session={'single_panel_axes':{'largura_mm':1200,'altura_mm':18}},
                  cabinet_answers={'profundidade_mm':600})
        self.assertEqual(r['overall_mm'],[1200,600,18])
    def test_sparse_wrong_model_thickness_not_accepted(self):
        self.assertEqual(weak_axes(OCR,{**OBS,'cabinet':{'kind':'other','chapa_mm':80}}),{})
    def test_sparse_another_view_layout_not_accepted(self):
        self.assertEqual(weak_axes(OCR+'\nVISTA LATERAL',OBS),{})
        self.assertEqual(weak_axes(OCR.replace('VISTA FRONTAL','VISTA FRONTAL\nVISTA LATERAL'),OBS),{})
        self.assertEqual(explicit(EXPLICIT+'\n200,200: 1240\nLargura: 1240 mm'),{})
        self.assertEqual(weak_axes(OCR.replace('VISTA FRONTAL','Corte A-A'),OBS),{})
    def test_no_default_for_conflicts_or_holes(self):
        self.assertEqual(explicit(EXPLICIT+'\nLargura: 1240 mm'),{})
        self.assertEqual(explicit(EXPLICIT+'\nDois furos de 40 mm'),{})
        self.assertEqual(explicit(EXPLICIT.replace('Profundidade: 61,7 cm','61,7 cm')), {})
    def test_does_not_build_a_too_narrow_or_implausibly_thick_panel(self):
        self.assertIsNone(model({'largura_mm':1200,'profundidade_mm':36,'altura_mm':18}))
        self.assertIsNone(model({'largura_mm':1200,'profundidade_mm':600,'altura_mm':180}))

if __name__=='__main__': unittest.main()
