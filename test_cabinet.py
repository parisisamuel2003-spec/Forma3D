from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch,Mock
from PIL import Image
import app
import vision
from cabinet import preview,input_fields
from labelled_dimensions import back_panel
from engine import parse_geometry,skp,geometry_json

def facts(w=1100,h=650,d=380,doors=2):
    return {'views':['frontal','lateral'],'dimensions':[], 'components':['armário retangular'],
            'uncertainties':[], 'measurements':[], 'relations':[], 'cabinet':{
        'kind':'rectangular','complex':False,'largura_mm':w,'altura_mm':h,'profundidade_mm':d,'portas':doors,
        'chapa_mm':None,'porta_mm':None,'folga_mm':None}}

class Cabinets(TestCase):
    def test_precisao_e_portas_separadas(self):
        data=preview(facts(),{})
        self.assertEqual(data['overall_mm'],[1100,380,650])
        s,parts,q,_=parse_geometry(data)
        self.assertFalse(q); self.assertEqual(len(parts),6)
        self.assertFalse(vision.interference_pairs(parts))
        doors=parts[-2:];self.assertEqual(doors[0].size,(549,18,650))
        self.assertEqual(doors[1].xyz[0]-(doors[0].xyz[0]+doors[0].size[0]),2)
        self.assertEqual(data['cabinet_preview']['sources']['porta_mm'],'estimada')
        self.assertTrue(data['cabinet_preview']['preview_only'])
        self.assertEqual(geometry_json(s,parts)['overall_mm'],[1100,380,650])

    def test_painel_traseiro_separado_na_geometria_e_no_skp(self):
        f=facts()
        f['cabinet']['fundo_mm']=6
        data=preview(f,{})
        s,parts,q,_=parse_geometry(data)
        self.assertFalse(q)
        self.assertEqual(data['cabinet_preview']['back_status'],'modeled')
        back=next(part for part in parts if part.name=='Fundo')
        self.assertEqual(back.xyz,(18,374,18))
        self.assertEqual(back.size,(1064,6,614))
        self.assertEqual(len(parts),7)
        self.assertFalse(vision.interference_pairs(parts))
        self.assertEqual(geometry_json(s,parts)['overall_mm'],[1100,380,650])
        with TemporaryDirectory() as tmp:
            target=Path(tmp)/'com-fundo.skp'
            skp(s,parts,target)
            from openskp import SkpFile
            parsed=SkpFile.open(target).parse()
            self.assertEqual(len(parsed.root.instances),7)
            self.assertEqual(len(parsed.definitions),7)

    def test_fundo_pendente_nao_e_ausencia_confirmada(self):
        unknown=preview(facts(),{})
        self.assertEqual(unknown['cabinet_preview']['back_status'],'pending')
        self.assertEqual(len(unknown['pieces']),6)
        self.assertIn('Fundo a confirmar', ' '.join(unknown['warnings']))
        without=preview(facts(),{},input_fields({'fundo_mm':'0'}))
        self.assertEqual(without['cabinet_preview']['back_status'],'absent')
        self.assertNotIn('Fundo',[p['name'] for p in without['pieces']])
        self.assertEqual(input_fields({'fundo_mm':'0,6 cm'}),{'fundo_mm':6})
        with self.assertRaises(ValueError):
            input_fields({'fundo_mm':'0,5 mm'})
        self.assertTrue(preview(facts(d=100),{}, {'fundo_mm':90})['questions'])
        self.assertEqual(preview(facts(),{},blocked={'fundo_mm'})['cabinet_preview']['back_status'],'pending')

    def test_texto_distingue_fundo_e_profundidade(self):
        self.assertEqual(back_panel(['Profundidade: 36 cm','Fundo: MDF 6 mm']),(6,False))
        self.assertEqual(back_panel(['Sem painel traseiro']),(0,False))
        self.assertEqual(back_panel(['Fundo: 6 mm','Sem fundo']),(None,True))
        self.assertEqual(back_panel(['Profundidade: 36 cm']),(None,False))

    def test_outro_armario_sem_portas(self):
        s,p,q,_=parse_geometry(preview(facts(800,900,400,0),{}))
        self.assertEqual(len(p),4);self.assertFalse(q);self.assertFalse(vision.interference_pairs(p))
        self.assertEqual((s.largura,s.altura,s.profundidade),(80,90,40))

    def test_sem_conjeturar_portas(self):
        data=preview(facts(doors=None),{})
        self.assertEqual(len(data['pieces']),4)
        self.assertTrue(any('quantidade não confirmada' in msg for msg in data['warnings']))

    def test_so_pergunta_cota_essencial(self):
        data=preview(facts(d=None),{})
        self.assertEqual(data['cabinet_preview']['missing'],['profundidade_mm'])
        self.assertEqual(len(data['questions']),1)
        self.assertFalse(data['pieces'])
        fixed=preview(facts(d=None),{}, {'profundidade_mm':415})
        self.assertEqual(fixed['overall_mm'],[1100,415,650])
        self.assertEqual(fixed['cabinet_preview']['sources']['profundidade_mm'],'informada')

    def test_conflito_nao_vira_estimativa_essencial(self):
        data=preview(facts(),{'largura_total':1200})
        self.assertEqual(data['cabinet_preview']['missing'],['largura_mm'])
        self.assertIn('conflitantes',data['questions'][0])
        self.assertEqual(preview(facts(),{'largura_total':1200},{'largura_mm':1150})['overall_mm'][0],1150)
        self.assertTrue(preview(facts(),{},blocked={'largura_mm'})['questions'])

    def test_reducao_de_chamadas_e_reaproveitamento(self):
        im=Image.new('RGB',(60,60)); session={}
        with patch('vision.offline_ocr',return_value='') as ocr,patch('vision._chat',return_value=facts(d=None)) as chat:
            native='Ficha vetorial: caixa retangular'
            self.assertTrue(vision.analyze(im,native,'',session=session)['questions'])
            data=vision.analyze(im,native,'',session=session,cabinet_answers={'profundidade_mm':380})
            self.assertEqual(len(data['pieces']),6)
            self.assertEqual(ocr.call_count,1);self.assertEqual(chat.call_count,1)
            vision.analyze(im,native,'',session=session,cabinet_answers={'profundidade_mm':385,'porta_mm':20})
            self.assertEqual(chat.call_count,1)

    def test_deduz_cota_quando_a_equacao_permite(self):
        f=facts(w=None)
        f['measurements']=[{'name':'soma','mm':2200,'source':'cota explícita de dois módulos iguais'}]
        f['relations']=[{'terms':[{'name':'soma','coefficient':1},{'name':'largura_mm','coefficient':-2}],
                         'rhs_mm':0,'source':'duas caixas de largura igual'}]
        with patch('vision.offline_ocr',return_value=''),patch('vision._chat',return_value=f):
            m=vision.analyze(Image.new('RGB',(50,50)),'Ficha vetorial: dois módulos iguais','')
        self.assertEqual(m['overall_mm'][0],1100)
        self.assertEqual(m['cabinet_preview']['sources']['largura_mm'],'calculada')

    def test_manual_independe_de_ia_e_ocr(self):
        with patch('vision._chat') as chat,patch('vision.offline_ocr') as ocr:
            data=vision.analyze(None,'','',cabinet_answers={'largura_mm':1000,'profundidade_mm':450,'altura_mm':600,'portas':2},manual_cabinet=True)
            self.assertEqual(len(parse_geometry(data)[1]),6)
            chat.assert_not_called();ocr.assert_not_called()
        edited=vision.analyze(None,'','',session={'cabinet_base':{'largura_mm':1000,'altura_mm':600,'profundidade_mm':450,'portas':2}},
                              cabinet_answers={'porta_mm':20},manual_cabinet=True)
        self.assertEqual(edited['pieces'][-1]['size_mm'][1],20)
        self.assertEqual(edited['overall_mm'],[1000,450,600])

    def test_campos_e_formas_nao_suportadas(self):
        self.assertEqual(input_fields({'folga_mm':'2,5 mm','portas':'0','largura_mm':'   '}),{'folga_mm':2.5,'portas':0})
        for bad in ('nan','1,8','3 cm','-1'):
            with self.assertRaises(ValueError): input_fields({'portas':bad})
        f=facts();f['cabinet']['complex']=True
        self.assertIsNone(preview(f,{}))
        self.assertTrue(preview(facts(w=30),{})['questions'])

    def test_interface_bloqueia_resposta_vazia_antes_da_ia(self):
        stub=Mock();stub.busy=False;stub.cabinet_inputs={'altura_mm':Mock(get=Mock(return_value='  '))};stub.answers={}
        stub.user_dimensions={};stub.cabinet_mode=False;stub.im=object()
        app.App.run_ai(stub)
        stub.error.assert_called_once()
        self.assertIn('preencha',stub.error.call_args.args[0].lower())
        stub.progress_begin.assert_not_called()

    def test_fluxo_importa_pdf_exporta_skp(self):
        import fitz
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            with fitz.open() as doc:
                page=doc.new_page(); page.insert_text((40,100),'Armario 1100 x 650 x 380 mm, duas portas');doc.save(root/'armario.pdf')
            im,txt,_=vision.load_reference(root/'armario.pdf')
            self.assertIn('1100',txt)
            with patch('vision.offline_ocr',return_value=''),patch('vision._chat',return_value=facts()):
                s,p,q,_=parse_geometry(vision.analyze(im,txt,''))
            self.assertEqual(len(p),6);self.assertFalse(q)
            skp(s,p,root/'Forma3D_PREVIA.skp')
            self.assertGreater((root/'Forma3D_PREVIA.skp').stat().st_size,100)
            from openskp import SkpFile
            parsed=SkpFile.open(root/'Forma3D_PREVIA.skp').parse()
            self.assertEqual(len(parsed.definitions),6)
            self.assertEqual(len(parsed.root.instances),6)
            self.assertEqual(sorted(round(vision.math.dist(c.a,c.b)*25.4) for c in parsed.dimensions),[380,650,1100])
