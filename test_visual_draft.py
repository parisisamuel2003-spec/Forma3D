from unittest import TestCase
from unittest.mock import Mock, patch
from PIL import Image
from app import App
from engine import parse_geometry
from vision import analyze
from visual_draft import provisional

def evidence(w=1000,d=500,h=720):
    return {'views':['frontal'],'dimensions':[],'components':['mesa curvada'],'uncertainties':[],
            'visual_volume':{'largura_mm':w,'profundidade_mm':d,'altura_mm':h}}

def partial(origin=(0,0,700)):
    return {'unit':'mm','overall_mm':[1000,500,720],'questions':['Qual o perfil dos pés?'],'warnings':[],
            'pieces':[{'name':'Tampo','shape':'box','origin_mm':origin,'size_mm':[1000,500,20]}]}

class VisualDraft(TestCase):
    def test_volume_externo_de_mesa(self):
        draft=provisional(evidence(),{})
        self.assertEqual(draft['kind'],'envelope')
        s,p,_,_=parse_geometry(draft['model'])
        self.assertEqual((s.largura,s.altura,s.profundidade),(100,72,50))
        self.assertEqual(len(p),1)

    def test_preserva_peca_parcial(self):
        draft=provisional(evidence(),{},candidate=partial())
        self.assertEqual(draft['kind'],'partial')
        self.assertEqual(parse_geometry(draft['model'])[1][0].name,'Tampo')
        self.assertEqual(provisional(evidence(),{},candidate=partial((0,0,710)))['kind'],'envelope')

    def test_dimensao_desconhecida_nao_vira_numero(self):
        self.assertEqual(provisional(evidence(d=None),{}),{'kind':'reference','missing':['Profundidade']})
        self.assertEqual(provisional(evidence(),{'largura_total':900})['kind'],'reference')
        self.assertEqual(provisional(evidence(),{},blocked={'largura_total'})['kind'],'reference')

    def test_analise_mostra_volume_antes_de_pecas(self):
        intermediate=[]
        with patch('vision.offline_ocr',return_value=''),patch('vision._chat',side_effect=[evidence(),partial()]):
            data=analyze(Image.new('RGB',(66,66)),'','',on_preview=intermediate.append,
                         user_dimensions={'largura_mm':1000,'profundidade_mm':500,'altura_mm':720})
        self.assertEqual(intermediate[0]['kind'],'envelope')
        self.assertEqual(data['visual_draft']['kind'],'partial')
        self.assertTrue(data['questions'])

    def test_exportacao_e_projeto_bloqueados(self):
        stub=Mock();stub.busy=False;stub.visual_draft={'kind':'envelope'}
        App.export(stub);App.save_project(stub)
        self.assertEqual(stub.error.call_count,2)
        stub.format.get.assert_not_called()

    def test_volume_pode_evoluir_para_parcial(self):
        stub=Mock();stub.analysis_revision=7;stub.parts=[];stub.visual_draft=None;stub.preview_meta=None
        volume=provisional(evidence(),{})
        App.show_visual_draft(stub,volume,7)
        self.assertEqual(stub.parts[0].name,'Envelope externo (referência)')
        App.show_visual_draft(stub,provisional(evidence(),{},candidate=partial()),7)
        self.assertEqual(stub.parts[0].name,'Tampo')
        App.show_visual_draft(stub,volume,6)
        self.assertEqual(stub.parts[0].name,'Tampo')
