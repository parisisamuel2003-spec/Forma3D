from unittest import TestCase
from unittest.mock import patch
from PIL import Image
from multiview import fuse
from vision import analyze
from engine import parse_geometry

def observation(view,box,**volume):
    return {'views':[view],'dimensions':[],'components':['móvel'],'uncertainties':[],
            'image_scale':{'view':view,'complete':True,'outline':box},'visual_volume':volume}

def model(w=1000,d=400,h=500):
    return {'unit':'mm','questions':[],'warnings':[],'overall_mm':[w,d,h],
        'pieces':[{'name':'Tampo','shape':'box','origin_mm':[0,0,h-20],'size_mm':[w,d,20]},
                  {'name':'Lado','shape':'box','origin_mm':[0,0,0],'size_mm':[18,d,h-20]}]}

class MultiView(TestCase):
    def test_cadeia_frente_e_lateral(self):
        a=observation('front',[100,300,900,700]);b=observation('side',[250,250,650,750])
        n,t,_,_=fuse([(a,(1000,1000)),(b,(1000,1000))],{},{},set(),{'largura_mm':1000})
        self.assertEqual(n,{'largura_mm':1000,'altura_mm':500,'profundidade_mm':400})
        self.assertEqual(t['altura_mm'],'estimada pela imagem')
        self.assertEqual(t['profundidade_mm'],'estimada por duas vistas')

    def test_proporcao_real_pixels_nao_percentual(self):
        a=observation('front',[100,100,600,600])
        n,*_=fuse([(a,(1000,500))],{},{},set(),{'largura_mm':1000})
        self.assertEqual(n['altura_mm'],500)

    def test_perspectiva_e_recorte_nao_estimam(self):
        for view,box in [('perspective',[100,100,900,900]),('front',[0,100,700,700])]:
            n,*_=fuse([(observation(view,box),(800,800))],{},{},set(),{'largura_mm':1000})
            self.assertNotIn('altura_mm',n)

    def test_conflito_e_prioridade_humana(self):
        a=observation('front',None,largura_mm=1000)
        b=observation('top',None,largura_mm=1020)
        n,_,_,bad=fuse([(a,(800,800)),(b,(800,800))],{},{},set())
        self.assertNotIn('largura_mm',n);self.assertIn('largura_mm',bad)
        n,t,w,bad=fuse([(a,(800,800)),(b,(800,800))],{},{},set(),{'largura_mm':1050})
        self.assertEqual(n['largura_mm'],1050);self.assertEqual(t['largura_mm'],'informada');self.assertTrue(w)
        self.assertNotIn('largura_mm',bad)

    def test_fluxo_duas_vistas_e_estimativa_nao_exportavel(self):
        a=observation('front',[100,300,900,700]);b=observation('side',[250,250,650,750])
        im=Image.new('RGB',(1000,1000)); session={}; stage=[]
        with patch('vision.offline_ocr',return_value='') as ocr,patch('vision._chat',side_effect=[a,b,model()]) as chat:
            res=analyze(im,'','',session=session,extra_views=[(im,'')],user_dimensions={'largura_mm':1000},on_preview=stage.append)
            self.assertEqual(res['visual_draft']['kind'],'estimated')
            self.assertEqual(stage[0]['model']['overall_mm'],[1000,400,500])
            self.assertIn('estimado', ' '.join(res['warnings']))
            self.assertEqual(res['pieces'],[])
            self.assertEqual(len(res['questions']),2)
            self.assertTrue(session['raster_ai_pending'])
            res=analyze(im,'','',session=session,cabinet_answers={'altura_mm':500,'profundidade_mm':400},
                        user_dimensions={'largura_mm':1000},extra_views=[(im,'')])
            self.assertEqual(res['visual_draft']['kind'],'estimated')
            self.assertEqual(len(parse_geometry(res)[1]),2)
            self.assertEqual(ocr.call_count,2);self.assertEqual(chat.call_count,3)

    def test_cota_digitada_nao_pode_ser_trocada_pela_ia(self):
        im=Image.new('RGB',(250,250));a=observation('unknown',None)
        with patch('vision.offline_ocr',return_value=''),patch('vision._chat',side_effect=[a,model(1020),model(1000)]):
            res=analyze(im,'','',user_dimensions={'largura_mm':1000,'profundidade_mm':400,'altura_mm':500})
        self.assertEqual(res['overall_mm'][0],1000)

    def test_tres_vistas_corrobora_proporcoes_sem_inventar_precisao(self):
        front=observation('front',[100,250,900,650])
        side=observation('side',[200,200,600,700])
        top=observation('top',[100,300,900,620])
        n,t,note,bad=fuse([(x,(1000,1000)) for x in (front,side,top)],{},{},set(),
                          {'largura_mm':1000})
        self.assertEqual(n,{'largura_mm':1000,'altura_mm':500,'profundidade_mm':400})
        self.assertEqual(t['profundidade_mm'],'estimada pela imagem')
        self.assertFalse(bad)
        self.assertTrue(any('2 (lateral)' in warning and '3 (superior)' in warning for warning in note))

    def test_uma_vista_nao_pode_contornar_uma_cota_compartilhada_conflitante(self):
        front=observation('front',[100,250,900,650])
        side=observation('side',[200,200,600,700],altura_mm=750)
        n,t,note,bad=fuse([(x,(1000,1000)) for x in (front,side)],{},{},set(),
                          {'largura_mm':1000,'altura_mm':500})
        self.assertEqual(n,{'largura_mm':1000,'altura_mm':500})
        self.assertEqual(t['altura_mm'],'informada')
        self.assertTrue(any('2 (lateral): escala incompatível' in warning for warning in note))
        self.assertNotIn('altura_mm',bad)

    def test_triangulo_divergente_nao_aceita_apenas_primeira_estimativa(self):
        front=observation('front',[100,250,900,650])
        side=observation('side',[200,200,680,600])
        top=observation('top',[100,300,900,620])
        n,_,warn,bad=fuse([(x,(1000,1000)) for x in (front,side,top)],{},{},set(),
                         {'largura_mm':1000})
        self.assertEqual(n,{'largura_mm':1000})
        self.assertEqual(bad,{'altura_mm','profundidade_mm'})
        self.assertEqual(sum('informe só esta cota' in x for x in warn),2)

    def test_vista_distorcida_nao_altera_cotas_validas(self):
        front=observation('front',[100,100,900,850])
        n,t,note,bad=fuse([(front,(1000,1000))],
                          {'largura_mm':1000,'altura_mm':500},{},set())
        self.assertEqual(n,{'largura_mm':1000,'altura_mm':500})
        self.assertIn('escala incompatível',note[0])
        self.assertEqual(t,{'largura_mm':'lida','altura_mm':'lida'})
        self.assertFalse(bad)
