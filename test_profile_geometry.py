import math,struct
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import ezdxf
from PIL import Image
from openskp import SkpFile
from drawing import shapes
from engine import parse_geometry,geometry_json,skp,dxf,stl,cutlist
from profile_geometry import signed_area
from vision import analyze

OUTLINE=[[0,0],[1200,0],[1200,400],[450,400],[450,900],[0,900]]
U_OUTLINE=[[0,0],[1200,0],[1200,900],[900,900],[900,310],[360,310],[360,900],[0,900]]

def sample(plane='xy',outline=OUTLINE):
    size={'xy':[1200,900,18],'xz':[1200,18,900],'yz':[18,1200,900]}[plane]
    return {'unit':'mm','questions':[],'warnings':[],'overall_mm':size,'pieces':[
        {'name':'Tampo em L','origin_mm':[0,0,0],'size_mm':size,'shape':'profile',
         'profile':{'plane':plane,'points_mm':outline}}]}

def volume(p):
    result=0
    for face in p.faces:
        x=p.points[face[0]]
        for i in range(1,len(face)-1):
            y,z=p.points[face[i]],p.points[face[i+1]]
            result+=sum(x[j]*(y[(j+1)%3]*z[(j+2)%3]-y[(j+2)%3]*z[(j+1)%3]) for j in range(3))/6
    return result

class Profiles(TestCase):
    def test_tampo_em_l_preserva_area_e_volume(self):
        for plane in ('xy','xz','yz'):
            _,parts,_,_=parse_geometry(sample(plane));p=parts[0]
            self.assertAlmostEqual(signed_area(p.profile.points_mm),705000)
            self.assertAlmostEqual(volume(p),12690000)
            edges=Counter(tuple(sorted((a,b))) for f in p.faces for a,b in zip(f,f[1:]+f[:1]))
            self.assertEqual(set(edges.values()),{2})
            self.assertEqual(len(p.points),12)
            self.assertTrue(shapes(parts))
    def test_contorno_invalido_nao_exporta(self):
        for outline in ([[0,0],[1200,900],[0,900],[1200,0]],
                        [[0,0],[1200,0],[500,0],[1200,900],[0,900]],
                        [[0,0],[1200,0],[1200,800],[0,800]],
                        [[0,0],[1201,0],[1200,900],[0,900]]):
            with self.assertRaises(ValueError):parse_geometry(sample(outline=outline))
    def test_salvar_reabrir_contorno(self):
        s,p,_,_=parse_geometry(sample(outline=list(reversed(OUTLINE))))
        payload=geometry_json(s,p)
        self.assertEqual(payload['pieces'][0]['profile']['plane'],'xy')
        self.assertEqual(parse_geometry(payload)[1][0].points,p[0].points)
    def test_skp_dxf_stl_preservam_recorte(self):
        s,p,_,_=parse_geometry(sample())
        with TemporaryDirectory() as tmp:
            root=Path(tmp);skp(s,p,root/'tampo.skp');dxf(s,p,root/'tampo2d.dxf',flat=True);dxf(s,p,root/'tampo3d.dxf',faces=True);stl(p,root/'tampo.stl')
            parsed=SkpFile.open(root/'tampo.skp').parse()
            self.assertEqual(len(parsed.root.instances),1)
            component=next(iter(parsed.definitions.values()))
            self.assertEqual(len(component.faces),8)
            coords=[tuple(round(n*25.4,3) for n in (v.x,v.y,v.z)) for v in component.vertices.values()]
            self.assertIn((450,400,18),coords)
            self.assertNotIn((1200,900,18),coords)
            doc=ezdxf.readfile(root/'tampo2d.dxf')
            contours=list(doc.modelspace().query('LWPOLYLINE'))
            self.assertEqual(sorted(len(c) for c in contours),[4,4,6])
            self.assertFalse(doc.audit().errors)
            self.assertEqual(len(ezdxf.readfile(root/'tampo3d.dxf').modelspace().query('3DFACE')),14)
            raw=(root/'tampo.stl').read_bytes()
            self.assertEqual(struct.unpack_from('<I',raw,80)[0],20)
            with self.assertRaisesRegex(ValueError,'CSV'): cutlist(p,root/'pecas.csv')
    def test_skp_concavo_sem_diagonais_com_bordas_e_normais_corretas(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'recorte.skp'
            for modern in (True,False):
                for outline in (OUTLINE,U_OUTLINE):
                    for plane,axis in (('xy',2),('xz',1),('yz',0)):
                        with self.subTest(modern=modern,plane=plane,vertices=len(outline)):
                            spec,parts,_,_=parse_geometry(sample(plane,outline))
                            skp(spec,parts,path,modern=modern)
                            component=next(iter(SkpFile.open(path).parse().definitions.values()))
                            n=len(outline)
                            self.assertEqual(len(component.faces),n+2)
                            point=lambda vid: tuple(round(v*25.4,4) for v in
                                (component.vertices[vid].x,component.vertices[vid].y,component.vertices[vid].z))
                            self.assertEqual({frozenset((point(e.v1_id),point(e.v2_id))) for e in component.edges.values()},
                                {frozenset((parts[0].points[a],parts[0].points[b]))
                                 for k in range(n) for a,b in ((k,(k+1)%n),(k+n,(k+1)%n+n),(k,k+n))})
                            caps=[f for f in component.faces.values() if len(f.loops[0])==n]
                            self.assertEqual(len(caps),2)
                            for f in caps:
                                self.assertEqual(len(f.loops),1)
                                ring=[]
                                for eid,direction in f.loops[0]:
                                    edge=component.edges[eid]
                                    ring.append(point(edge.v1_id if direction==1 else edge.v2_id))
                                coords={p[axis] for p in ring}
                                self.assertEqual(len(coords),1)
                                self.assertAlmostEqual(f.normal[axis],1 if coords.pop() else -1)
                                polygon=[tuple(v for j,v in enumerate(p) if j!=axis) for p in ring]
                                self.assertAlmostEqual(abs(signed_area(polygon)),signed_area(outline))
    def test_fluxo_ia_retorna_perfil_em_vez_de_caixa(self):
        facts={'views':['superior'],'dimensions':['1200 e 900'],'components':['tampo em L'],'uncertainties':[],
               'visual_volume':{'largura_mm':1200,'profundidade_mm':900,'altura_mm':18}}
        with patch('vision.offline_ocr',return_value=''),patch('vision._chat',side_effect=[facts,sample()]) as chat:
            out=analyze(Image.new('RGB',(90,90)),'','',
                        user_dimensions={'largura_mm':1200,'profundidade_mm':900,'altura_mm':18})
        self.assertEqual(out['visual_draft']['kind'],'estimated')
        self.assertEqual(parse_geometry(out)[1][0].shape,'profile')
        self.assertEqual(chat.call_count,2)
