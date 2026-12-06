import os
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
import fitz
from PIL import Image, ImageDraw, ImageFont
from labelled_dimensions import extract
from vision import load_reference, analyze, offline_ocr

CAPTION=['Armario retangular - 3 portas','Largura: 110 cm','Altura: 60 cm','Profundidade: 36 cm']
EXPECTED={'largura_mm':1100,'altura_mm':600,'profundidade_mm':360}

class AutomaticReference(unittest.TestCase):
    def test_explicit_labels_and_order(self):
        self.assertEqual(extract(['\n'.join(CAPTION)]),(EXPECTED,set(),3))
        self.assertEqual(extract(['altura x largura x profundidade: 60 x 110 x 36 cm'])[0],EXPECTED)
        self.assertEqual(extract(['110 x 60 x 36 cm'])[0],{})
        self.assertEqual(extract(['Prateleira: largura 110 cm\nLargura interna 107 cm'])[0],{})
        self.assertEqual(extract(['\n'.join(CAPTION),'Largura: 130 cm'])[1],{'largura_mm'})
        self.assertIsNone(extract(['\n'.join(CAPTION),'Gavetas no lado esquerdo'])[2])

    def test_pdf_to_parts_without_manual_fields_or_model(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'fixture.pdf'
            with fitz.open() as doc:
                page=doc.new_page()
                page.draw_rect(fitz.Rect(120,105,440,270),color=(.2,.25,.3),fill=(.85,.85,.85))
                for x in (228,335): page.draw_line((x,105),(x,270))
                for index,s in enumerate(CAPTION): page.insert_text((120,320+24*index),s,fontsize=14)
                doc.save(p)
            im,txt,_=load_reference(p)
            with patch('vision._chat',side_effect=AssertionError('Não chamar modelo')), patch('vision.offline_ocr',side_effect=AssertionError('PDF já tem texto')):
                session={}
                r=analyze(im,txt,'',session=session)
                updated=analyze(im,txt,'',session=session,cabinet_answers={'porta_mm':15})
            self.assertEqual(updated['cabinet_preview']['fields']['porta_mm'],15)
            self.assertEqual(r['overall_mm'],[1100,360,600])
            self.assertEqual(r['questions'],[])
            self.assertEqual(len(r['pieces']),7)
            self.assertTrue(r['cabinet_preview']['preview_only'])

    @unittest.skipUnless(os.environ.get('FORMA3D_OCR_TEST_FOLDER'),'Fixture OCR requer dados instalados')
    def test_png_real_ocr_without_manual_fields(self):
        folder=os.environ['FORMA3D_OCR_TEST_FOLDER']
        fontpath=os.environ.get('FORMA3D_OCR_TEST_FONT','DejaVuSans.ttf')
        im=Image.new('RGB',(1200,900),'white')
        d=ImageDraw.Draw(im)
        font=ImageFont.truetype(fontpath,44)
        d.rectangle((160,80,1010,420),fill='#d9ddd6',outline='black',width=3)
        for x in (443,726): d.line((x,80,x,420),fill='black',width=3)
        for i,s in enumerate(CAPTION): d.text((170,520+i*70),s,font=font,fill='black')
        with TemporaryDirectory() as base:
            path=Path(base)/'fixture.png'; im.save(path)
            im,txt,_=load_reference(path)
            with patch('vision.offline_ocr',side_effect=lambda pic:offline_ocr(pic,folder,language='eng')), patch('vision._chat',side_effect=AssertionError('Não chamar modelo')):
                r=analyze(im,txt,'')
        self.assertEqual(r['overall_mm'],[1100,360,600])
        self.assertEqual(len(r['pieces']),7)

    def test_open_cabinet_runs_offline_when_labelled(self):
        text='\n'.join(['Armário aberto',*CAPTION[1:],'Sem fundo'])
        self.assertEqual(extract([text]),(EXPECTED,set(),0))
        self.assertIsNone(extract([text,'Armário retangular - 2 portas'])[2])
        self.assertIsNone(extract([text,'Tem gavetas'])[2])
        with patch('vision._chat',side_effect=AssertionError('Sem IA')), \
             patch('vision.offline_ocr',side_effect=AssertionError('PDF com texto')):
            session={}
            r=analyze(Image.new('RGB',(80,80),'white'),text,'',session=session)
            modified=analyze(Image.new('RGB',(80,80),'white'),text,'',session=session,cabinet_answers={'fundo_mm':6})
        self.assertEqual(len(r['pieces']),4)
        self.assertEqual(r['overall_mm'],[1100,360,600])
        self.assertEqual(r['cabinet_preview']['back_status'],'absent')
        self.assertEqual(len(modified['pieces']),5)
        self.assertIn('Fundo',[p['name'] for p in modified['pieces']])

    def test_catalogue_remembers_rear_and_shelves_without_inventing_geometry(self):
        text='\n'.join([*CAPTION,'Possui três prateleiras com regulagem', 'Traseira revestida'])
        image=Image.new('RGB',(80,80),'white')
        with patch('vision._chat',side_effect=AssertionError('Não carregar Qwen')), \
             patch('vision.offline_ocr',side_effect=AssertionError('PDF com texto')):
            session={}
            preview=analyze(image,text,'',session=session)
            edited=analyze(image,text,'',session=session,cabinet_answers={'fundo_mm':6})
            conflict=analyze(image,text+'\nSem fundo','')
        self.assertEqual(preview['cabinet_preview']['shelf_count'],3)
        self.assertTrue(preview['cabinet_preview']['rear_confirmed'])
        self.assertEqual(preview['cabinet_preview']['back_status'],'pending')
        self.assertFalse(any(p['name']=='Fundo' or 'Prateleira' in p['name'] for p in preview['pieces']))
        self.assertEqual(edited['cabinet_preview']['shelf_count'],3)
        self.assertEqual(edited['cabinet_preview']['back_status'],'modeled')
        self.assertIn('Fundo',[p['name'] for p in edited['pieces']])
        self.assertEqual(conflict['cabinet_preview']['back_status'],'pending')
        self.assertIn('discordam',' '.join(conflict['warnings']))

    def test_catalogue_axis_order_excludes_packaging(self):
        text=('Armário 2 Portas II Y37\nTampo em Tamburato 37 mm\nEstrutura em MDP 15 mm\n'
              'Medidas do produto: 770 x 444 x 1606mm (C x P x A);\n'
              'Medidas da embalagem:\n100 x 300 x 500 mm (C x P x A)')
        self.assertEqual(extract([text]),({'largura_mm':770,'profundidade_mm':444,'altura_mm':1606},set(),2))
        self.assertEqual(extract(['Altura\n0,670M\nLargura\n1,200M\nProfundidade\n0,290M'])[0],
                         {'largura_mm':1200,'altura_mm':670,'profundidade_mm':290})
        self.assertEqual(extract(['Medidas do produto: 100 x 200 x 300mm'])[0],{})

    @unittest.skipUnless(os.environ.get('FORMA3D_REALQA'),'Amostras públicas baixadas para validação local')
    def test_original_manufacturer_pdf_and_scanned_page(self):
        root=Path(os.environ['FORMA3D_REALQA'])
        folder=os.environ['FORMA3D_OCR_TEST_FOLDER']
        for file,expected in [('artany.pdf',[770,444,1606]),('balcao.pdf',[745,444,750])]:
            im,txt,_=load_reference(root/file)
            for layer in [txt,'']:
                with patch('vision.offline_ocr',side_effect=lambda pic:offline_ocr(pic,folder,language='eng')), patch('vision._chat',side_effect=AssertionError('Não chamar modelo')):
                    r=analyze(im,layer,'')
                self.assertEqual(r['overall_mm'],expected)
                self.assertEqual(r['questions'],[])
                self.assertEqual(len(r['pieces']),6)
                self.assertEqual(r['cabinet_preview']['fields']['tampo_mm'],37)

    @unittest.skipUnless(os.environ.get('FORMA3D_REALQA'),'Amostras públicas baixadas para validação local')
    def test_original_unlabelled_product_diagram(self):
        from dimension_diagram import visible_axes
        folder=os.environ['FORMA3D_OCR_TEST_FOLDER']
        root=Path(os.environ['FORMA3D_REALQA'])
        im,txt,_=load_reference(root/'ivar.jpg')
        ocr=lambda pic:offline_ocr(pic,folder,language='eng')
        self.assertEqual(visible_axes(Image.new('RGB',(900,900),'white'),ocr),{})
        with patch('vision.offline_ocr',side_effect=ocr), patch('vision._chat',side_effect=OSError('Motor desligado')):
            r=analyze(im,txt,'')
        self.assertEqual(r['overall_mm'],[800,300,830])
        self.assertEqual(r['visual_draft']['kind'],'diagram')
