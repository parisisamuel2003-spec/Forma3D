import unittest
from unittest.mock import patch
from PIL import Image

from engine import parse_geometry
from geometry_evidence import identify,check_footprint
from vision import analyze

DIMS=dict(largura_mm=1630,profundidade_mm=1280,altura_mm=755)
BASE='Medidas do produto: 1630 x 1280 x 755 mm (L x P x A)\n'
REF=BASE+'Tampo com espessura de 27 mm e retorno à esquerda, visto de frente.\nFaixa traseira: 540 mm de profundidade. O braço esquerdo tem 430 mm de largura.'
MISSING=REF.replace('O braço esquerdo tem 430 mm de largura.','Largura do braço esquerdo não cotada.')
U=BASE+'Tampo com espessura 27 mm e abertura na frente. Faixa traseira: 540 mm de profundidade. Braço esquerdo: 325 mm de largura. Braço direito: 365 mm.'
BOX={'name':'Tampo reto','shape':'box','origin_mm':[0,0,728],'size_mm':[1630,1280,27]}
LEGS=[dict(name=f'Pé {i}',shape='box',origin_mm=[x,y,0],size_mm=[62,62,728])
      for i,(x,y) in enumerate(((0,0),(0,1218),(1568,1218)))]
L_POINTS=[[0,0],[430,0],[430,740],[1630,740],[1630,1280],[0,1280]]
U_POINTS=[[0,0],[325,0],[325,740],[1265,740],[1265,0],[1630,0],[1630,1280],[0,1280]]
IM=Image.new('RGB',(120,120),'white')

def data(poly=None):
    p={**BOX}
    if poly:
        p.update(name='Tampo com recorte',shape='profile',profile={'plane':'xy','points_mm':poly})
    return dict(unit='mm',overall_mm=[1630,1280,755],pieces=[p,*LEGS],questions=[],warnings=[])

def facts():
    return dict(views=['frente'],dimensions=[],components=['caixa, tampo, laterais'],uncertainties=[],
                cabinet={'kind':'rectangular','portas':0,'complex':False},visual_volume=DIMS.copy())

class ShapeEvidence(unittest.TestCase):
    def test_l_and_u_not_interchangeable(self):
        for ref,good,wrong in ((REF,L_POINTS,U_POINTS),(U,U_POINTS,L_POINTS)):
            f=identify([ref]);self.assertIsNotNone(f)
            self.assertTrue(check_footprint(f,parse_geometry(data(good))[1],DIMS))
            self.assertFalse(check_footprint(f,parse_geometry(data(wrong))[1],DIMS))
            self.assertFalse(check_footprint(f,parse_geometry(data())[1],DIMS))
        wrong_arm=[[530 if x==430 else x,y] for x,y in L_POINTS]
        self.assertFalse(check_footprint(identify([REF]),parse_geometry(data(wrong_arm))[1],DIMS))

    def test_wrong_classification_does_not_become_cabinet_or_exportable_model(self):
        for ref in (REF,U,BASE+'Console com frente semicircular e tampo de 27 mm.'):
            with self.subTest(ref=ref), patch('vision.offline_ocr',return_value=''),                 patch('vision._chat',side_effect=[facts(),data(),data()]) as chat:
                result=analyze(IM,ref,'')
            self.assertEqual(chat.call_count,3)
            self.assertNotIn('cabinet_preview',result)
            self.assertEqual(result['shape_refinement'],'view')
            self.assertEqual(result['visual_draft']['kind'],'envelope')
            self.assertEqual(result['pieces'],[])
            self.assertTrue(result['questions'])

    def test_exact_cotated_l_profile_remains_exportable(self):
        with patch('vision.offline_ocr',return_value=''),patch('vision._chat',side_effect=[facts(),data(L_POINTS)]):
            result=analyze(IM,REF,'')
        self.assertEqual(result['questions'],[])
        self.assertEqual(parse_geometry(result)[1][0].shape,'profile')

    def test_missing_width_is_asked_offline_and_resume_preserves_profile(self):
        s={}
        with patch('vision._chat',side_effect=AssertionError('Não ligar a IA só para achar a lacuna')):
            result=analyze(IM,MISSING,'',session=s)
        self.assertEqual(result['shape_refinement'],'measure')
        self.assertEqual(result['visual_draft']['kind'],'envelope')
        self.assertEqual(len(result['questions']),1)
        q=result['questions'][0]
        self.assertIn('largura do braço esquerdo',q)
        with patch('vision.offline_ocr',return_value=''),patch('vision._chat',side_effect=[facts(),data(L_POINTS)]):
            done=analyze(IM,MISSING,'Respostas confirmadas:\n'+q+': 43 cm',session=s)
        self.assertEqual(done['questions'],[])
        self.assertEqual(done['pieces'][0]['shape'],'profile')

    def test_no_false_form_for_small_curved_accessory(self):
        self.assertIsNone(identify(['Armário retangular com puxador curvo e tampa plana.']))

    def test_box_in_partial_result_is_not_shown_as_proven_part(self):
        guessed=data()
        guessed['questions']=['Qual o material?']
        with patch('vision.offline_ocr',return_value=''),patch('vision._chat',side_effect=[facts(),guessed]):
            r=analyze(IM,REF,'')
        self.assertEqual(r['visual_draft']['kind'],'envelope')
        self.assertEqual(r['shape_refinement'],'view')

    @unittest.skipUnless(__import__('sys').platform=='win32','Teste Tk no Windows')
    def test_app_offers_view_without_an_armario_shortcut(self):
        from app import App
        a=App()
        self.addCleanup(a.destroy)
        a.update()
        with patch('vision.offline_ocr',return_value=''),patch('vision._chat',side_effect=[facts(),data(),data()]):
            out=analyze(IM,REF,'')
        a.ai_result(out,a.analysis_revision,{})
        self.assertEqual(a.preview_btn.cget('text'),'Adicionar vista superior cotada')
        self.assertEqual(a.answers,{})
        self.assertIsNone(a.preview_meta)
        self.assertEqual(a.visual_draft['kind'],'envelope')
        with patch.object(a,'error') as error:
            a.export()
            error.assert_called_once()
            self.assertIn('não pode ser exportada',error.call_args.args[0])


class ExplicitLSlabTest(unittest.TestCase):
    def test_resume_uses_only_valid_right_arm_cota(self):
        from geometry_evidence import Footprint, single_l_slab
        f=Footprint('l', depth=340, missing_side='direito', return_side='direita')
        axes=dict(largura_mm=1532, profundidade_mm=889, altura_mm=34)
        src=['Bancada em L\nEspessura da chapa: 34 mm']
        self.assertIsNone(single_l_slab(f,src,axes))
        self.assertIsNone(single_l_slab(f,src,axes,f.question()+': 1600 mm'))
        self.assertIsNone(single_l_slab(f,src+['Espessura da chapa: 33 mm'],axes,f.question()+': 515 mm'))
        self.assertIsNone(single_l_slab(f,src+['Dois tampos'],axes,f.question()+': 515 mm'))
        self.assertIsNone(single_l_slab(f,src,{**axes,'altura_mm':730},f.question()+': 515 mm'))
        pieces,questions,_=single_l_slab(f,src,axes,f.question()+': 51,5 cm')
        self.assertEqual(questions,[])
        self.assertEqual(pieces[0]['profile']['points_mm'],
                         [(0,549),(1017,549),(1017,0),(1532,0),(1532,889),(0,889)])

    def test_complete_left_return_preserves_orientation(self):
        from geometry_evidence import Footprint, single_l_slab
        f=Footprint('l',depth=210,left=370,return_side='esquerda')
        axes=dict(largura_mm=1513,profundidade_mm=772,altura_mm=32)
        p,_,_=single_l_slab(f,['Tampo em L\nEspessura da chapa: 32 mm'],axes)
        self.assertEqual(p[0]['profile']['points_mm'],
                         [(0,0),(370,0),(370,562),(1513,562),(1513,772),(0,772)])
