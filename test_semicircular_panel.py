import math
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw,ImageFont
import fitz
from cabinet import collect_replies
from engine import parse_geometry,dxf,skp
from profile_geometry import signed_area
from semicircular_panel import evidence,model,QUESTIONS,ERROR_MM
from vision import analyze,load_reference

class SemicircularPanelTest(unittest.TestCase):
    def test_pdf_creates_curved_solid_without_qwen_and_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with fitz.open() as doc:
                p=doc.new_page()
                for i,line in enumerate(['Tampo semicircular','Vista superior','Raio: 610 mm','Largura: 1220 mm','Espessura: 31 mm']):
                    p.insert_text((60,60+i*25),line)
                doc.save(root/'referencia.pdf')
            pic,txt,_=load_reference(root/'referencia.pdf')
            with patch('vision._chat',side_effect=AssertionError('loaded Qwen')):
                result=analyze(pic,txt,'')
            self.assertEqual(result['visual_draft']['kind'],'measured_parts')
            spec,parts,q,_=parse_geometry(result)
            self.assertFalse(q)
            self.assertEqual(tuple(parts[0].size),(1220,610,31))
            coords=parts[0].profile.points_mm
            self.assertGreater(len(coords),32)
            area=math.pi*610**2/2
            self.assertAlmostEqual(abs(signed_area(coords))/area,1,delta=.001)
            for a,b in zip(coords,coords[1:]):
                distance=math.hypot((a[0]+b[0])/2-610,(a[1]+b[1])/2)
                self.assertLessEqual(610-distance,ERROR_MM+1e-9)
            dxf(spec,parts,root/'curva.dxf',faces=True)
            skp(spec,parts,root/'curva.skp')
            import ezdxf
            from openskp import SkpFile
            self.assertEqual(len(ezdxf.readfile(root/'curva.dxf').modelspace().query('3DFACE')),len(parts[0].faces))
            model_skp=SkpFile.open(root/'curva.skp').parse()
            self.assertEqual(len(model_skp.root.instances),1)
            definition=next(iter(model_skp.definitions.values()))
            self.assertEqual(len(definition.faces),len(coords)+2)

    @unittest.skipUnless(os.environ.get('FORMA3D_ORTHO_OCR') and os.environ.get('FORMA3D_ORTHO_FONT'),
                         'Requer dados e fonte para OCR real')
    def test_reads_a_semicircular_raster_without_qwen(self):
        im=Image.new('RGB',(1400,1050),'white')
        pen=ImageDraw.Draw(im)
        font=ImageFont.truetype(os.environ['FORMA3D_ORTHO_FONT'],43)
        pen.arc((330,80,1100,850),180,360,fill='black',width=5)
        pen.line((330,465,1100,465),fill='black',width=5)
        rows=['Tampo semicircular','Vista superior','Raio: 536 mm','Largura: 1072 mm','Espessura: 26 mm']
        for i,row in enumerate(rows):
            pen.text((150,540+i*75),row,font=font,fill='black')
        with patch.dict(os.environ,{'FORMA3D_TESSDATA':os.environ['FORMA3D_ORTHO_OCR']}), \
             patch('vision._chat',side_effect=AssertionError('loaded Qwen')):
            result=analyze(im,'','')
        self.assertEqual(result['overall_mm'],[1072,536,26])
        self.assertFalse(result['questions'])

    def test_diameter_means_only_thickness_is_missing_and_resume_is_local(self):
        session={}
        source='Chapa semicircular única\nDiâmetro: 102 cm'
        im=Image.new('RGB',(300,300),'white')
        with patch('vision._chat',side_effect=AssertionError('loaded Qwen')):
            before=analyze(im,source,'',session=session)
            self.assertEqual(before['questions'],[QUESTIONS['thickness']])
            self.assertFalse(before['pieces'])
            data,notes=collect_replies({QUESTIONS['thickness']:'2,7 cm'})
            done=analyze(im,source,'\n'.join(notes),session=session,cabinet_answers=data)
        self.assertEqual(done['overall_mm'],[1020,510,27])
        self.assertFalse(done['questions'])

    def test_missing_radius_and_invalid_replies_stay_pending(self):
        session={}
        source='Tampo único semicircular\nEspessura da chapa: 24 mm'
        im=Image.new('RGB',(300,300),'white')
        with patch('vision._chat',side_effect=AssertionError('loaded Qwen')):
            result=analyze(im,source,'',session=session)
            self.assertEqual(result['questions'],[QUESTIONS['radius']])
            invalid=analyze(im,source,QUESTIONS['radius']+': 4 mm',session=session)
            self.assertFalse(invalid['pieces'])
            self.assertEqual(invalid['questions'],[QUESTIONS['radius']])

    def test_rejects_radius_disagreements_holes_and_general_curves(self):
        header='Tampo semicircular\nRaio: 600 mm\nEspessura: 32 mm'
        for extra in ('\nDiâmetro: 1190 mm','\nLargura: 1180 mm','\nRaio: 601 mm',
                      '\nDois furos: 18 mm','\nApoio inferior: 80 mm'):
            with self.subTest(extra=extra):
                self.assertIsNone(evidence(header+extra))
        self.assertIsNone(evidence(header.replace('Tampo semicircular','Móvel com frente curva')))
        self.assertIsNone(model({'radius':1510,'thickness':43}))

    def test_supported_max_radius_stays_inside_point_budget(self):
        r=model({'radius':1500,'thickness':35})
        self.assertTrue(r['pieces'])
        from profile_geometry import MAX_PROFILE_VERTICES
        self.assertLessEqual(len(r['pieces'][0]['profile']['points_mm']),MAX_PROFILE_VERTICES)
