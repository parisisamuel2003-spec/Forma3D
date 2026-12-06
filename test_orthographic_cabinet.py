import os
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw, ImageFont
from orthographic_cabinet import read_orthographic_cabinet
from vision import analyze

OCR="""ARMARIO DE DUAS PORTAS - COTAS EM mm
VISTA FRONTAL VISTA LATERAL
600 mm
1100 mm 360 mm
Chapas: 18 mm. Duas portas iguais. Sem gavetas.
55,430: 600
90,430: mm
326,697: 1100
376,697: mm
736,697: 360
768,697: mm
220,833: 18
248,833: mm
"""


def drawing():
    im=Image.new('RGB',(1400,900),'white')
    d=ImageDraw.Draw(im)
    d.rectangle((220,225,790,570),outline='black',width=4)
    d.rectangle((231,236,779,559),outline='black',width=2)
    d.line((505,236,505,559),fill='black',width=4)
    d.line((480,360,480,412),fill='black',width=4)
    d.line((530,360,530,412),fill='black',width=4)
    d.rectangle((990,225,1176,570),outline='black',width=4)
    d.line((1001,236,1001,559),fill='black',width=2)
    d.line((220,592,790,592),fill='black',width=2)
    d.line((990,592,1176,592),fill='black',width=2)
    return im


class OrthographicShortcut(unittest.TestCase):
    def test_ocr_only_builds_six_separate_pieces(self):
        with patch('vision.offline_ocr',return_value=OCR) as ocr, \
             patch('vision._chat',side_effect=AssertionError('O modelo não deve carregar')):
            data=analyze(drawing(),'','')
        ocr.assert_called_once()
        self.assertEqual(data['overall_mm'],[1100,360,600])
        self.assertEqual(len(data['pieces']),6)
        self.assertEqual(data['questions'],[])
        self.assertNotEqual(data['cabinet_preview']['sources']['chapa_mm'],'estimada')

    def test_ocr_only_reads_and_edits_back_without_qwen(self):
        session={}
        with patch('vision.offline_ocr',return_value=OCR+'Fundo: MDF 6 mm\n') as ocr, \
             patch('vision._chat',side_effect=AssertionError('O modelo não deve carregar')):
            data=analyze(drawing(),'','',session=session)
            self.assertIn('Fundo',[p['name'] for p in data['pieces']])
            self.assertEqual(data['cabinet_preview']['fields']['fundo_mm'],6)
            data=analyze(drawing(),'','',session=session,cabinet_answers={'fundo_mm':0})
            self.assertNotIn('Fundo',[p['name'] for p in data['pieces']])
            self.assertEqual(data['cabinet_preview']['back_status'],'absent')
        ocr.assert_called_once()

    def test_axis_conflict_does_not_build(self):
        self.assertIsNone(read_orthographic_cabinet(drawing(),OCR.replace('736,697: 360','736,697: 630')))
        self.assertIsNone(read_orthographic_cabinet(drawing(),OCR+'800,697: 375mm\n'))

    def test_divider_or_drawers_require_detailed_analysis(self):
        im=drawing()
        ImageDraw.Draw(im).line((223,390,787,390),fill='black',width=4)
        self.assertIsNone(read_orthographic_cabinet(im,OCR))
        self.assertIsNone(read_orthographic_cabinet(drawing(),OCR.replace('Sem gavetas','Com gavetas')))

    @unittest.skipUnless(os.environ.get('FORMA3D_ORTHO_OCR'), 'Requer dados OCR reais')
    def test_real_ocr_without_qwen(self):
        im=drawing()
        d=ImageDraw.Draw(im)
        font=ImageFont.truetype(os.environ['FORMA3D_ORTHO_FONT'],37)
        for xy, caption in [
            ((125,65),'ARMARIO DE DUAS PORTAS - COTAS EM mm'),
            ((280,140),'VISTA FRONTAL'),((935,140),'VISTA LATERAL'),
            ((54,370),'600 mm'),((435,604),'1100 mm'),((1005,604),'360 mm'),
            ((145,735),'Chapas: 18 mm. Duas portas iguais. Sem gavetas.')]:
            d.text(xy,caption,fill='black',font=font)
        with patch.dict(os.environ, {'FORMA3D_TESSDATA':os.environ['FORMA3D_ORTHO_OCR']}), \
             patch('vision._chat',side_effect=AssertionError('OCR não escolheu o caminho rápido')):
            from vision import offline_ocr
            read=offline_ocr(im)
            self.assertIsNotNone(read_orthographic_cabinet(im,read,read_crop=offline_ocr), repr(read))
            data=analyze(im,'','')
        self.assertEqual(data['overall_mm'],[1100,360,600])
        self.assertEqual(len(data['pieces']),6)
        self.assertEqual(data['questions'],[])


    @unittest.skipUnless(os.environ.get('FORMA3D_ORTHO_OCR'), 'Requer dados OCR reais')
    def test_windows_reference_ignores_external_dimension_rails(self):
        with Image.open(Path(__file__).parent / 'test_fixtures' / 'armario-cotado-windows.png') as im, \
             patch.dict(os.environ, {'FORMA3D_TESSDATA':os.environ['FORMA3D_ORTHO_OCR']}), \
             patch('vision._chat',side_effect=AssertionError('O desenho de comparação deve usar o caminho rápido')):
            data=analyze(im,'','')
        self.assertEqual(data['overall_mm'],[1100,360,600])
        self.assertEqual(len(data['pieces']),6)
        self.assertEqual(data['questions'],[])
