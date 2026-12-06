import base64
import io
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PIL import Image
from openskp import SkpFile
from engine import parse_geometry, skp
from part_recovery import QUESTIONS, answer_updates
from profile_geometry import signed_area
from vision import analyze, load_reference, view_sheet
from visual_draft import provisional

REF=('Tampo único em L\nMedidas do produto: 1600 x 1200 x 740 mm (L x P x A)\n'
     'Espessura do tampo: 3 cm\nRecorte à direita\n')
SIDE='Profundidade do braço principal: 600 mm'

class PartRecovery(unittest.TestCase):
    def test_two_views_one_missing_answer_and_no_reanalysis(self):
        image=Image.new('RGB',(450,350),'white')
        session={}
        with patch('vision.offline_ocr',return_value=''),patch('vision._chat',side_effect=AssertionError('Não chamar o modelo')):
            d=analyze(image,REF,'',session=session,extra_views=[(image,SIDE)])
            self.assertEqual(d['questions'],[QUESTIONS['recorte_x']])
            self.assertEqual(d['visual_draft']['model']['pieces'][0]['size_mm'],[1600,600,30])
            session['part_answers']=answer_updates({QUESTIONS['recorte_x']:'95 cm'})
            with patch('vision.read_view',side_effect=AssertionError('Não reler nenhuma referência')):
                d=analyze(None,'','',session=session)
        self.assertEqual(d['questions'],[])
        self.assertEqual(d['pieces'][0]['shape'],'profile')
        s,p,_,_=parse_geometry(d)
        self.assertAlmostEqual(signed_area(p[0].profile.points_mm),1600*1200-950*600)
        self.assertEqual(d['visual_draft']['kind'],'measured_parts')
        with TemporaryDirectory() as out:
            path=Path(out)/'measured.skp';skp(s,p,path)
            model=SkpFile.open(path).parse()
            self.assertEqual(len(model.root.instances),1)
            verts=[tuple(round(n*25.4,1) for n in (v.x,v.y,v.z)) for item in model.definitions.values() for v in item.vertices.values()]
            self.assertNotIn((1600,0,30),verts)
            self.assertIn((650,0,30),verts)

    def test_uses_complementary_sides_and_asks_nothing_when_coted(self):
        im=Image.new('RGB',(100,100))
        text=REF+SIDE+'\nLargura do braço lateral: 650 mm'
        with patch('vision._chat',side_effect=AssertionError('Não chamar IA')):
            out=analyze(im,text,'')
        self.assertEqual(out['questions'],[])
        self.assertEqual(len(out['pieces'][0]['profile']['points_mm']),6)

    def test_does_not_guess_handed_side(self):
        im=Image.new('RGB',(100,100))
        text=REF.replace('Recorte à direita','')+SIDE+'\nLargura do braço lateral: 650 mm'
        with patch('vision._chat',side_effect=AssertionError('Não chamar IA')):
            out=analyze(im,text,'')
        self.assertEqual(out['questions'],[QUESTIONS['side']])
        self.assertEqual(out['visual_draft']['model']['pieces'][0]['shape'],'box')
        with self.assertRaises(ValueError): answer_updates({QUESTIONS['side']:'meio'})

    def test_partial_keeps_individually_valid_pieces(self):
        data={'unit':'mm','warnings':[],'questions':['Medida restante?'],'pieces':[
            {'name':'Peça medida','size_mm':[700,400,15],'origin_mm':[0,0,10],'shape':'box'},
            {'name':'Fora dos limites','size_mm':[100,100,15],'origin_mm':[800,0,0],'shape':'box'},
            {'name':'Sem posição','size_mm':[100,100,15],'shape':'box'}]}
        d=provisional({'visual_volume':{'largura_mm':750,'profundidade_mm':400}}, {},candidate=data)
        self.assertEqual(d['missing'],['Altura'])
        self.assertEqual([p['name'] for p in d['model']['pieces']],['Peça medida'])

    def test_geometry_reviewer_receives_both_views(self):
        def png(color):
            f=io.BytesIO()
            Image.new('RGB',(170,170),color).save(f,format='PNG')
            return base64.b64encode(f.getvalue()).decode()
        sheet=Image.open(io.BytesIO(base64.b64decode(view_sheet([png('red'),png('blue')]))))
        self.assertEqual(sheet.getpixel((400,400)),(255,0,0))
        self.assertEqual(sheet.getpixel((1200,400)),(0,0,255))

    @unittest.skipUnless(os.environ.get('FORMA3D_REALQA'),'Amostras públicas baixadas para validação local')
    def test_official_desk_and_drawer_preserve_measured_parts(self):
        root=Path(os.environ['FORMA3D_REALQA'])
        for file,expected in [('connect.pdf',[1700,720,37]),('drawer-y37.pdf',[440,440,37])]:
            im,txt,_=load_reference(root/file)
            with patch('vision._chat',side_effect=AssertionError('Não chamar o modelo')):
                out=analyze(im,txt,'')
            self.assertEqual(out['visual_draft']['kind'],'measured_parts')
            self.assertEqual(out['pieces'][0]['size_mm'],expected)
            s,p,_,_=parse_geometry(out)
            with TemporaryDirectory() as folder:
                path=Path(folder)/'measured.skp'; skp(s,p,path)
                self.assertEqual(len(SkpFile.open(path).parse().root.instances),len(p))

    def test_parts_table_checks_codes_quantities_and_real_openings(self):
        from part_recovery import mirage_shelving
        text=('Biblioteca Mirage\n100,100: 530\n100,102: 147\n'
              '633,436: 9902\n713,436: 02\n798,436: 1770x295x12\n'
              '633,450: 9903\n713,450: 06\n798,450: 506x295x12\n'+'130,130: 310\n'*5)
        pieces,questions,notes=mirage_shelving([text])
        self.assertEqual(len(pieces),8)
        self.assertEqual(questions,[])
        self.assertEqual(pieces[-1]['origin_mm'][-1],148)
        self.assertIn('1 mm',' '.join(notes))
        self.assertIsNone(mirage_shelving([text.replace('713,450: 06','713,450: 05')]))

    @unittest.skipUnless(os.environ.get('FORMA3D_REALQA'),'Amostras públicas baixadas para validação local')
    def test_official_shelf_parts_and_skp(self):
        im,txt,_=load_reference(Path(os.environ['FORMA3D_REALQA'])/'shelf-chokito.pdf')
        with patch('vision._chat',side_effect=AssertionError('Sem IA ou digitação')):
            out=analyze(im,txt,'')
        self.assertEqual(out['overall_mm'],[530,295,1770])
        s,p,_,_=parse_geometry(out)
        self.assertEqual(len(p),8)
        self.assertEqual([part.xyz[2] for part in p[2:]],[1758,1436,1114,792,470,148])
        with TemporaryDirectory() as folder:
            path=Path(folder)/'mirage.skp'; skp(s,p,path)
            self.assertEqual(len(SkpFile.open(path).parse().root.instances),8)

    @unittest.skipUnless(sys.platform=='win32','Teste Tk no Windows')
    def test_one_question_actual_tk_flow(self):
        from app import App
        class Sync:
            def __init__(self,target,daemon): self.target=target
            def start(self): self.target()
        a=App(); self.addCleanup(a.destroy); a.update()
        a.im=Image.new('RGB',(350,350),'white')
        a.text=REF+SIDE
        with patch('app.threading.Thread',Sync),patch('app.needs_setup',return_value=False),patch('vision._chat',side_effect=AssertionError('Fluxo determinístico')):
            a.ai_btn.invoke();a.update()
            self.assertEqual(list(a.answers),[QUESTIONS['recorte_x']])
            self.assertEqual(len(a.parts),1)
            a.answers[QUESTIONS['recorte_x']].set('95 cm')
            a.resume_btn.invoke();a.update()
            self.assertEqual(a.parts[0].shape,'profile')
            self.assertEqual(a.answers,{})


COUNTER_REF = """
Balcão Tamburato Atendimento II
1477
1477
1140
260
600
730
Sobretampo e laterais em Tamburato 50mm.
Tampo e estrutura em MDP 15mm.
Longarinas em MDP 25mm.
Medidas do Produto: 1477 x 1477 x 1140mm (CxPxA)
Medidas da Embalagem: 1550x680x170mm
1310x775x100mm
6113 - CHARUTO/PRETO
"""
COUNTER_EXTRA='Profundidade do braço esquerdo do tampo de trabalho: 62 cm'
COUNTER_EXTRA_UPPER='Profundidade do braço esquerdo do sobretampo: 275 mm'


class CounterRecovery(unittest.TestCase):
    def test_counter_asks_only_uncoted_arms_then_exports_profiles(self):
        from part_recovery import COUNTER_QUESTIONS
        from engine import dxf
        import ezdxf
        im=Image.new('RGB',(200,200),'white')
        session={}
        with patch('vision._chat',side_effect=AssertionError('Sem Qwen')), patch('vision.offline_ocr',side_effect=AssertionError('Sem OCR no PDF')):
            out=analyze(im,COUNTER_REF,'',session=session)
            self.assertEqual(out['questions'],list(COUNTER_QUESTIONS.values()))
            self.assertEqual([p['size_mm'] for p in out['pieces']],[[1477,600,15],[1477,260,50]])
            self.assertEqual([p['origin_mm'][2] for p in out['pieces']],[715,1090])
            self.assertEqual(out['overall_mm'],[1477,1477,1140])
            out=analyze(im,COUNTER_REF,'',session={},extra_views=[(im,COUNTER_EXTRA),(im,COUNTER_EXTRA_UPPER)])
            self.assertEqual(out['questions'],[])
            self.assertEqual([p['shape'] for p in out['pieces']],['profile','profile'])
            session['part_answers']=answer_updates({COUNTER_QUESTIONS['retorno_tampo_mm']:'62 cm'})
            only_upper=analyze(None,'','',session=session)
            self.assertEqual(only_upper['questions'],[COUNTER_QUESTIONS['retorno_sobretampo_mm']])
            session['part_answers'].update(answer_updates({COUNTER_QUESTIONS['retorno_sobretampo_mm']:'275'}))
            self.assertEqual(analyze(None,'','',session=session)['pieces'],out['pieces'])
        s,p,_,_=parse_geometry(out)
        self.assertEqual([signed_area(part.profile.points_mm) for part in p],
                         [1477*600+620*(1477-600),1477*260+275*(1477-260)])
        self.assertEqual(p[1].xyz[2]+p[1].size[2]-(p[0].xyz[2]+p[0].size[2]),410)
        with TemporaryDirectory() as tmp:
            skp(s,p,Path(tmp)/'balcao.skp')
            dxf(s,p,Path(tmp)/'balcao.dxf',faces=True)
            self.assertEqual(len(SkpFile.open(Path(tmp)/'balcao.skp').parse().root.instances),2)
            self.assertEqual(len(ezdxf.readfile(Path(tmp)/'balcao.dxf').modelspace().query('3DFACE')),28)

    def test_catalogue_is_not_applied_to_other_revisions(self):
        from part_recovery import atendimento_counter, COUNTER_QUESTIONS
        dims=dict(zip(('largura_mm','profundidade_mm','altura_mm'),(1477,1477,1140)))
        for text in (COUNTER_REF.replace('6113','6114'),COUNTER_REF.replace('\n600\n','\n700\n'),
                     COUNTER_REF.replace('1477 x 1477 x 1140','1500 x 1477 x 1140')):
            self.assertIsNone(atendimento_counter([text],dims))
        _,missing,_=atendimento_counter([COUNTER_REF,COUNTER_EXTRA,COUNTER_EXTRA.replace('62 cm','65 cm'),COUNTER_EXTRA_UPPER],dims)
        self.assertEqual(missing,[COUNTER_QUESTIONS['retorno_tampo_mm']])
        _,missing,_=atendimento_counter([COUNTER_REF],dims,{'retorno_tampo_mm':1477,'retorno_sobretampo_mm':260})
        self.assertEqual(missing,[COUNTER_QUESTIONS['retorno_tampo_mm']])

    @unittest.skipUnless(sys.platform=='win32','Teste Tk no Windows')
    def test_partial_counter_flow_in_tk(self):
        from app import App
        from part_recovery import COUNTER_QUESTIONS
        class Sync:
            def __init__(self,target,daemon): self.target=target
            def start(self): self.target()
        a=App(); self.addCleanup(a.destroy); a.update()
        a.im=Image.new('RGB',(350,350),'white')
        a.text=COUNTER_REF
        left_top,left_upper=COUNTER_QUESTIONS.values()
        with patch('app.threading.Thread',Sync),patch('app.needs_setup',return_value=False),patch('vision._chat',side_effect=AssertionError('Fluxo determinístico')):
            a.ai_btn.invoke();a.update()
            self.assertEqual(list(a.answers),[left_top,left_upper])
            self.assertEqual([p.shape for p in a.parts],['box','box'])
            a.answers[left_top].set('620')
            a.resume_btn.invoke();a.update()
            self.assertEqual(list(a.answers),[left_upper])
            self.assertEqual([p.shape for p in a.parts],['profile','box'])
            a.answers[left_upper].set('275')
            a.resume_btn.invoke();a.update()
            self.assertEqual(a.answers,{})
            self.assertEqual([p.shape for p in a.parts],['profile','profile'])
