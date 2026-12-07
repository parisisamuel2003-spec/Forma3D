import unittest,tempfile,struct
from pathlib import Path
from engine import *
from drawing import pdf,shapes
from vision import load_reference
class Tests(unittest.TestCase):
    def test_dimensions(self):
        for s in [Spec(),Spec(tipo='painel',largura=190,altura=100,profundidade=3),Spec(tipo='gaveteiro',largura=300,altura=100,profundidade=55,prateleiras=0,colunas=3,gavetas=12),Spec(tipo='gaveteiro',largura=120,altura=100,prateleiras=0,colunas=2,gavetas=8),Spec(tipo='armario',portas=2,colunas=2),Spec(tipo='mesa',prateleiras=0),Spec(tipo='bancada',prateleiras=0)]:
            with self.subTest(s=s.tipo):
                p=build(s); pts=[q for x in p for q in x.points]; self.assertEqual([round(max(v[i] for v in pts)-min(v[i] for v in pts),5) for i in range(3)],[s.largura*10,s.profundidade*10,s.altura*10]); self.assertTrue(shapes(p))
                for a,b,o,val in dimensions(s): self.assertAlmostEqual(math.dist(a,b),val*10)
                for x in p:
                    for y in p:
                        if x is y:continue
                        overlap=[min(x.xyz[i]+x.size[i],y.xyz[i]+y.size[i])-max(x.xyz[i],y.xyz[i]) for i in range(3)]
                        self.assertFalse(min(overlap)>1e-6,(x.name,y.name,overlap))
    def test_reject(self):
        with self.assertRaises(ValueError):build(Spec(largura=1))
        with self.assertRaises(ValueError):build(Spec(tipo='gaveteiro',prateleiras=0,colunas=3,gavetas=8))
    def test_invalid_thickness(self):
        for t in (0.05,65):
            with self.assertRaises(ValueError): build(Spec(tipo='mesa',prateleiras=0,largura=198,altura=110,profundidade=45,espessura=t))
    def test_vision_schema_can_reject_unsupported(self):
        from vision import FIELDS
        self.assertIn('nao_suportado',FIELDS['tipo']['enum'])
    def test_export(self):
        import ezdxf
        s=Spec();p=build(s)
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);stl(p,d/'x.stl'); self.assertEqual((d/'x.stl').stat().st_size,84+600*len(p));cutlist(p,d/'x.csv')
            for flat in (True,False):
                dxf(s,p,d/'x.dxf',flat); doc=ezdxf.readfile(d/'x.dxf'); self.assertEqual(doc.units,4); self.assertFalse(doc.audit().errors)
            pdf(s,p,d/'x.pdf','Estante'); im,text,n=load_reference(d/'x.pdf');self.assertEqual(n,1);self.assertIn('Estante',text)
    def test_ai_geometry(self):
        data={'unit':'mm','questions':[],'warnings':[],'overall_mm':[1200,600,750],'pieces':[
            {'name':'Tampo','shape':'box','origin_mm':[0,0,732],'size_mm':[1200,600,18]},
            *[{'name':f'Pe {x} {y}','shape':'cylinder','origin_mm':[x,y,0],'size_mm':[40,40,732]} for x in (0,1160) for y in (0,560)]]}
        s,p,q,w=parse_geometry(data)
        self.assertEqual(len(p),5); self.assertEqual(s.altura,75); self.assertTrue(shapes(p))
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); import ezdxf
            dxf(s,p,root/'faces.dxf',faces=True)
            doc=ezdxf.readfile(root/'faces.dxf')
            self.assertFalse(doc.audit().errors)
            self.assertEqual(len(doc.modelspace().query('3DFACE')),6+4*(48+2*46))
            self.assertFalse(doc.modelspace().query('3DSOLID'))
            stl(p,root/'mesh.stl'); self.assertEqual((root/'mesh.stl').stat().st_size,84+50*sum(len(f)-2 for x in p for f in x.faces))
            skp(s,p,root/'model.skp'); self.assertGreater((root/'model.skp').stat().st_size,100)
        self.assertEqual(len(parse_geometry(geometry_json(s,p))[1]),5)
        data['overall_mm']=[1300,600,750]
        with self.assertRaises(ValueError): parse_geometry(data)
        data['questions']=['Qual a espessura?']; self.assertIsNone(parse_geometry(data)[0])
    def test_staged_analysis(self):
        from unittest.mock import patch
        from PIL import Image
        import vision
        facts={'views':['superior'],'dimensions':['1200 x 600 x 18 mm'],'components':['chapa'],'uncertainties':[]}
        model={'unit':'mm','questions':[],'warnings':[],'overall_mm':[1200,600,18],
               'pieces':[{'name':'Painel','shape':'box','origin_mm':[0,0,0],'size_mm':[1200,600,18]}]}
        with patch('vision.offline_ocr',return_value='1200 mm'),patch('vision._chat',side_effect=[facts,model]) as chat:
            self.assertEqual(len(parse_geometry(vision.analyze(Image.new('RGB',(50,50)),'','',user_dimensions={'largura_mm':1200,'profundidade_mm':600,'altura_mm':18}))[1]),1)
            self.assertEqual(chat.call_count,2)
        invalid=dict(model,overall_mm=[1300,600,18])
        with patch('vision.offline_ocr',return_value='1200 mm'),patch('vision._chat',side_effect=[facts,invalid,model]) as chat:
            self.assertEqual(parse_geometry(vision.analyze(Image.new('RGB',(50,50)),'','',user_dimensions={'largura_mm':1200,'profundidade_mm':600,'altura_mm':18}))[0].largura,120)
            self.assertEqual(chat.call_count,3)
    def test_staged_questions(self):
        from unittest.mock import patch
        from PIL import Image
        import vision
        facts={'views':[],'dimensions':[],'components':[],'uncertainties':['Espessura?']}
        missing={'unit':'mm','questions':['Qual a espessura?'],'warnings':[],'overall_mm':[],'pieces':[]}
        with patch('vision.offline_ocr',side_effect=RuntimeError('ausente')),patch('vision._chat',side_effect=[facts,missing]):
            data=vision.analyze(Image.new('RGB',(50,50)),'','')
            self.assertIsNone(parse_geometry(data)[0])
            self.assertTrue(data['warnings'])
    def test_dimension_diagnostic(self):
        data={'unit':'mm','questions':[],'warnings':[],'overall_mm':[1200,600,18],
              'pieces':[{'name':'Painel','shape':'box','origin_mm':[0,0,0],'size_mm':[1100,600,18]}]}
        with self.assertRaisesRegex(ValueError,'largura: declarado 1200 mm, gerado 1100 mm'):
            parse_geometry(data)
    def test_second_repair_and_progress(self):
        from unittest.mock import patch
        from PIL import Image
        import vision
        facts={'views':[],'dimensions':[],'components':[],'uncertainties':[]}
        good={'unit':'mm','questions':[],'warnings':[],'overall_mm':[1200,600,18],
              'pieces':[{'name':'Painel','shape':'box','origin_mm':[0,0,0],'size_mm':[1200,600,18]}]}
        bad=dict(good,overall_mm=[1300,600,18])
        progress=[]
        with patch('vision.offline_ocr',return_value='1200 mm'),patch('vision._chat',side_effect=[facts,bad,bad,good]) as chat:
            data=vision.analyze(Image.new('RGB',(50,50)),'','',progress.append,user_dimensions={'largura_mm':1200,'profundidade_mm':600,'altura_mm':18})
            self.assertEqual(parse_geometry(data)[0].largura,120)
            self.assertEqual(chat.call_count,4)
            self.assertTrue(progress[-1].startswith('5/5'))
            self.assertIn('declarado 1300 mm',chat.call_args_list[-1].args[2])
        with patch('vision.offline_ocr',return_value=''),patch('vision._chat',side_effect=[facts,bad,bad,bad]):
            data=vision.analyze(Image.new('RGB',(50,50)),'','',user_dimensions={'largura_mm':1200,'profundidade_mm':600,'altura_mm':18})
            self.assertTrue(data['questions'])
            self.assertFalse(data['pieces'])
    def test_deduce_dimensions(self):
        import vision
        facts={'measurements':[{'name':'total','mm':1100,'source':'cota frontal'},
            {'name':'folga','mm':4,'source':'cota folgas'}],
            'relations':[{'terms':[{'name':'total','coefficient':1},{'name':'porta','coefficient':-2},{'name':'folga','coefficient':-1}],
                          'rhs_mm':0,'source':'duas portas iguais e folga cotada'}]}
        derived,warnings=vision.solve_measurements(facts)
        self.assertEqual(len(derived),1)
        self.assertIn('porta = 548 mm',derived[0])
        self.assertEqual(warnings,[])
        facts['measurements']=facts['measurements'][:1]
        self.assertEqual(vision.solve_measurements(facts)[0],[])
    def test_resume_without_ocr(self):
        from unittest.mock import patch
        from PIL import Image
        import vision
        facts={'views':[],'dimensions':[],'components':[],'uncertainties':['Espessura?']}
        missing={'unit':'mm','questions':['Qual a espessura?'],'warnings':[],'overall_mm':[],'pieces':[]}
        good={'unit':'mm','questions':[],'warnings':[],'overall_mm':[1200,600,18],
              'pieces':[{'name':'Painel','shape':'box','origin_mm':[0,0,0],'size_mm':[1200,600,18]}]}
        session={}; im=Image.new('RGB',(50,50))
        with patch('vision.offline_ocr',return_value='1200 mm') as ocr,patch('vision._chat',side_effect=[facts,missing,good]) as chat:
            self.assertTrue(vision.analyze(im,'','',session=session,user_dimensions={'largura_mm':1200,'profundidade_mm':600,'altura_mm':18})['questions'])
            self.assertEqual(len(parse_geometry(vision.analyze(im,'','Espessura 18 mm',session=session,user_dimensions={'largura_mm':1200,'profundidade_mm':600,'altura_mm':18}))[1]),1)
            self.assertEqual(ocr.call_count,1)
            self.assertEqual(chat.call_count,3)
            self.assertIn('Espessura 18 mm',chat.call_args_list[-1].args[2])
if __name__=='__main__':unittest.main()



