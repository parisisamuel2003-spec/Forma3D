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
if __name__=='__main__':unittest.main()
