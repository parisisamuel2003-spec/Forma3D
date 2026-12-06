import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fitz
from PIL import Image
from openskp import SkpFile

from engine import dxf, parse_geometry, skp
from round_table import round_pedestal
from vision import analyze, load_reference, interference_pairs, offline_ocr

COTAS = """Mesa redonda com pedestal central
Diâmetro do tampo: 1,10 m
Altura total: 75 cm
Espessura do tampo: 3 cm
Diâmetro do pedestal: 120 mm
Diâmetro da base: 70 cm
Espessura da base: 2,5 cm"""

class CircularPedestal(unittest.TestCase):
    def test_pdf_cotado_genera_local_e_exporta_pecas(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            path=root/'mesa-redonda.pdf'
            with fitz.open() as doc:
                page=doc.new_page()
                page.draw_circle((210,160),105,color=(0,0,0))
                for i,line in enumerate(COTAS.splitlines()):
                    page.insert_text((65,295+22*i),line,fontsize=14)
                doc.save(path)
            image,txt,_=load_reference(path)
            with patch('vision._chat',side_effect=AssertionError('não usar Qwen')), \
                 patch('vision.offline_ocr',side_effect=AssertionError('PDF já tem texto')):
                result=analyze(image,txt,'')
            self.assertEqual(result['overall_mm'],[1100,1100,750])
            self.assertEqual(result['visual_draft']['kind'],'measured_parts')
            spec,parts,questions,_=parse_geometry(result)
            self.assertEqual([part.shape for part in parts],['cylinder']*3)
            self.assertFalse(questions)
            self.assertFalse(interference_pairs(parts))
            self.assertEqual(parts[1].size,(120,120,695))
            target=root/'mesa.skp'
            skp(spec,parts,target)
            self.assertEqual(len(SkpFile.open(target).parse().root.instances),3)
            dxf_path=root/'mesa.dxf'
            dxf(spec,parts,dxf_path,faces=True)
            import ezdxf
            document=ezdxf.readfile(dxf_path)
            self.assertFalse(document.audit().errors)
            self.assertEqual(document.units,4)
            self.assertGreater(len(document.modelspace().query('3DFACE')),200)

    def test_conflicts_missing_bad_fit_and_other_shapes_never_use_shortcut(self):
        for text in [COTAS+'\\nDiâmetro da base: 90 cm',
                     COTAS.replace('Espessura da base: 2,5 cm',''),
                     COTAS.replace('120 mm','80 cm'),
                     COTAS.replace('75 cm','4 cm'),
                     COTAS.replace('mesa redonda','mesa oval').replace('Mesa redonda','Mesa oval'),
                     COTAS+'\\nPedestal cônico',
                     COTAS.replace('75 cm','75')]:
            with self.subTest(note=text):
                self.assertIsNone(round_pedestal([text.replace('\\n','\n')]))

    def test_imagem_cotada_usa_ocr_sem_qwen(self):
        im=Image.new('RGB',(50,50),'white')
        with patch('vision.read_dimensioned_cabinet',return_value=None), \
             patch('vision.offline_ocr',return_value=COTAS) as ocr, \
             patch('vision._chat',side_effect=AssertionError('não usar Qwen')):
            result=analyze(im,'','')
        ocr.assert_called_once()
        self.assertEqual(len(result['pieces']),3)

    @unittest.skipUnless(os.environ.get('FORMA3D_ORTHO_OCR'),'Requer OCR real')
    def test_scan_cotado_e_rotacao_leve_com_ocr_real(self):
        folder=os.environ['FORMA3D_ORTHO_OCR']
        with fitz.open() as doc:
            page=doc.new_page()
            page.draw_circle((225,135),65,color=(0,0,0))
            for i,line in enumerate(COTAS.splitlines()):
                page.insert_text((65,253+28*i),line,fontsize=18)
            pix=page.get_pixmap(matrix=fitz.Matrix(2,2),alpha=False)
            image=Image.frombytes('RGB',[pix.width,pix.height],pix.samples)
        for scan in (image,image.rotate(1,fillcolor='white')):
            with self.subTest(size=scan.size):
                text=offline_ocr(scan,folder)
                self.assertIsNotNone(round_pedestal([text]),repr(text))
                with patch.dict(os.environ,{'FORMA3D_TESSDATA':folder}), \
                     patch('vision._chat',side_effect=AssertionError('O OCR deve bastar')):
                    result=analyze(scan,'','')
                self.assertEqual(result['overall_mm'],[1100,1100,750])
