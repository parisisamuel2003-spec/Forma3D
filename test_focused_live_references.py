"""Drive the Tk import flow using synthetic references and real OCR."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import fitz
from PIL import Image, ImageDraw, ImageFont
from app import App

class SynchronousWorker:
    def __init__(self,target,daemon): self.target=target
    def start(self): self.target()

def pdf(path, lines, profile=None):
    with fitz.open() as doc:
        page=doc.new_page(width=620,height=700)
        if profile:
            page.draw_polyline([fitz.Point(*p) for p in profile],color=(.2,.3,.4),width=1.6)
        for i,line in enumerate(lines):
            page.insert_text((60,300+26*i),line,fontsize=14)
        doc.save(path)

class FocusedLiveReferences(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.ui=App()
        self.addCleanup(self.ui.destroy)
        self.ui.geometry('1120x720')
        self.ui.update()
    def select(self,path):
        with patch('app.filedialog.askopenfilename',return_value=str(path)), patch('app.threading.Thread',SynchronousWorker), patch('app.needs_setup',return_value=False), patch('vision._chat',side_effect=AssertionError('Referência simples não deve chamar a IA')), patch('app.messagebox.showerror') as error:
            self.ui.select()
            self.ui.update()
            error.assert_not_called()
    def test_new_armario_from_raster_import_has_7_pieces_and_no_form(self):
        path=self.root/'Armario-inédito.png'
        im=Image.new('RGB',(1420,1050),'white')
        pen=ImageDraw.Draw(im)
        f=ImageFont.truetype('arial.ttf',40)
        pen.rectangle((245,95,1100,505),outline='black',width=4)
        pen.line((673,95,673,505),fill='black',width=4)
        for i,line in enumerate(('Armario retangular - 2 portas','Largura: 1219 mm','Altura: 837 mm','Profundidade: 381 mm','Fundo: 6 mm')):
            pen.text((170,600+66*i),line,font=f,fill='black')
        im.save(path)
        self.select(path)
        self.assertEqual(len(self.ui.parts),7,self.ui.status.get())
        self.assertIn('1219 × 837 × 381',self.ui.status.get())
        self.assertEqual(self.ui.cabinet_inputs,{})
        self.assertEqual(self.ui.answers,{})
        self.assertEqual(self.ui.preview_btn.cget('text'),'Editar cotas da prévia')

    def test_new_pedestal_pdf_asks_only_base_diameter_then_builds(self):
        path=self.root/'Mesa nova.pdf'
        pdf(path, ['Mesa redonda com pedestal central','Diametro do tampo: 1120 mm',
                   'Altura total: 718 mm','Espessura do tampo: 21 mm',
                   'Diametro do pedestal: 151 mm','Espessura da base: 24 mm'])
        self.select(path)
        self.assertEqual(list(self.ui.round_missing_inputs),['base_d'])
        self.assertFalse(self.ui.parts)
        self.ui.round_missing_inputs['base_d'].set('44 cm')
        self.ui.resume_btn.invoke()
        self.ui.update()
        self.assertEqual(len(self.ui.parts),3)
        self.assertEqual(sorted((tuple(p.size) for p in self.ui.parts)),[(151,151,673),(440,440,24),(1120,1120,21)])

    def test_new_left_notch_pdf_requests_one_exact_width(self):
        path=self.root/'Balcao novo.pdf'
        pdf(path,['Bancada em L','Largura: 1560 mm','Altura: 737 mm','Profundidade: 970 mm',
                  'Retorno a esquerda. Faixa traseira: 430 mm de profundidade.',
                  'Largura do braco esquerdo nao cotada.'],
            [(70,80),(372,80),(372,153),(193,153),(193,252),(70,252),(70,80)])
        self.select(path)
        self.assertEqual(len(self.ui.answers),1)
        self.assertIn('braço esquerdo',next(iter(self.ui.answers)))
        self.assertFalse(self.ui.cabinet_inputs)
        self.assertEqual(self.ui.visual_draft['kind'],'envelope')
        self.assertIsNone(self.ui.preview_btn)

if __name__=='__main__': unittest.main()
