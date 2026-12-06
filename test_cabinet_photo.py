import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch
from PIL import Image
from engine import parse_geometry, skp
from openskp import SkpFile
from vision import analyze, offline_ocr, load_reference
from visual_draft import provisional
from cabinet_photo import read_dimensioned_cabinet

class CabinetPhoto(TestCase):
    def test_blank_image_cannot_produce_cabinet(self):
        self.assertIsNone(read_dimensioned_cabinet(Image.new('RGB',(1084,662),'white'),
            lambda _: self.fail('Imagem sem móvel ou cotas não chama OCR')))
    def test_swapped_dimensions_do_not_render_partial_model(self):
        candidate={'unit':'mm','warnings':[],'questions':['Mais informação?'],'overall_mm':[600,360,1100],
            'pieces':[{'name':'Peça de referência incompatível','shape':'box','origin_mm':[0,0,0],'size_mm':[100,330,500]}]}
        evidence={'visual_volume':{'largura_mm':1100,'altura_mm':600,'profundidade_mm':360}}
        d=provisional(evidence,{},candidate=candidate)
        self.assertEqual(d['kind'],'envelope')
        self.assertEqual(d['model']['overall_mm'],[1100,360,600])

    @skipUnless(os.environ.get('FORMA3D_JOIA_QA'),'Imagem original usada nos testes locais')
    def test_original_product_view_without_input(self):
        root=Path(os.environ['FORMA3D_JOIA_QA'])
        ocr_dir=os.environ['FORMA3D_OCR_TEST_FOLDER']
        im,txt,_=load_reference(root/'3.jpg')
        for scale in (1,.9,.8,.7):
            photo=im.resize(tuple(round(v*scale) for v in im.size))
            with patch('vision.offline_ocr',side_effect=lambda pic,**kw:offline_ocr(pic,ocr_dir,**kw)),patch('vision._chat',side_effect=AssertionError('Sem Qwen ou digitação')):
                data=analyze(photo,txt,'')
            self.assertEqual(data['overall_mm'],[1100,360,600])
            self.assertEqual(data['questions'],[])
            self.assertEqual(data['cabinet_preview']['fields']['portas'],3)
            self.assertEqual(data['cabinet_preview']['sources']['chapa_mm'],'estimada')
            s,p,_,_=parse_geometry(data)
            self.assertEqual(len(p),7)
        with TemporaryDirectory() as temp:
            path=Path(temp)/'joia.skp'
            skp(s,p,path)
            parsed=SkpFile.open(path).parse()
            self.assertEqual(len(parsed.root.instances),7)
        for file in ('1.jpg','2.jpg','4.jpg'):
            self.assertIsNone(read_dimensioned_cabinet(Image.open(root/file),
              lambda img:offline_ocr(img,ocr_dir,language='eng')))
