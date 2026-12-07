import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from PIL import Image,ImageDraw
import fitz

import native_panel
from vision import analyze,load_reference,ocr_frame,cached_reference_ocr,positioned_words

def draw_test_sheet(page, depth=True, conflicting=False, hole=False):
    page.insert_text((70,39),'Painel - uma chapa retangular',fontsize=18)
    page.insert_text((140,105),'Vista superior',fontsize=15)
    page.insert_text((140,348),'Vista frontal',fontsize=15)
    page.draw_rect((150,145,424,310))
    page.draw_rect((150,382,424,422))

    def h(y,text):
        page.draw_line((150,y),(424,y))
        for x in (150,424):page.draw_line((x-4,y-4),(x+4,y+4))
        page.insert_text((257,y-7),text,fontsize=13)
    def v(x,lo,hi,text):
        page.draw_line((x,lo),(x,hi))
        for y in (lo,hi):page.draw_line((x-4,y-4),(x+4,y+4))
        page.insert_text((x+13,(lo+hi)/2+18),text,fontsize=13,rotate=90)
    h(465,'1240 mm') # same width in both views, only marked on front
    if depth:v(451,145,310,'567 mm')
    v(451,382,422,'24 mm')
    if conflicting:h(128,'1230 mm')
    if hole:page.draw_circle((250,230),9)

class NativePanel(unittest.TestCase):
    def run_form(self, tmp, **kwargs):
        path=Path(tmp)/'native.pdf'
        with fitz.open() as pdf:
            draw_test_sheet(pdf.new_page(width=620,height=570),**kwargs)
            pdf.save(path)
        return load_reference(path)

    def test_image_only_pdf_uses_ocr_for_a_panel_and_preserves_conflict(self):
        cotas='Painel - uma chapa retangular\nLargura: 1132 mm\nProfundidade: 467 mm\nEspessura: 23 mm'
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'scan.pdf'
            with fitz.open() as pdf:
                img=Image.new('RGB',(200,100),'white')
                from io import BytesIO
                data=BytesIO(); img.save(data,format='PNG')
                page=pdf.new_page(width=300,height=150)
                page.insert_image(page.rect,stream=data.getvalue())
                pdf.save(path)
            picture,text,_=load_reference(path)
            self.assertEqual(text,'')
            with patch('vision.offline_ocr',return_value=cotas), patch('vision._chat') as vlm:
                result=analyze(picture,text,'')
                self.assertEqual(result['overall_mm'],[1132,467,23])
                vlm.assert_not_called()
            with patch('vision.offline_ocr',return_value=cotas+'\nLargura: 1282 mm'), \
                    patch('vision._chat',side_effect=RuntimeError('not loaded')):
                try:
                    result=analyze(picture,text,'')
                except RuntimeError as exc:
                    self.assertEqual(str(exc),'not loaded')
                else:
                    self.assertFalse(result['pieces'] and not result['questions'])

    def test_vector_cotas_build_with_no_ocr_or_qwen(self):
        with tempfile.TemporaryDirectory() as tmp:
            im,text,_=self.run_form(tmp)
            with patch('vision._chat',side_effect=AssertionError('Qwen')),patch('vision.offline_ocr',side_effect=AssertionError('OCR')):
                result=analyze(im.copy(),text,'')
        self.assertEqual(result['overall_mm'],[1240,567,24])
        self.assertEqual(len(result['pieces']),1)

    def test_missing_depth_highlights_upper_view_and_resumes(self):
        with tempfile.TemporaryDirectory() as tmp:
            im,text,_=self.run_form(tmp,depth=False)
            session={}
            with patch('vision._chat',side_effect=AssertionError('Qwen')),patch('vision.offline_ocr',side_effect=AssertionError('OCR')):
                pending=analyze(im.copy(),text,'',session=session)
                self.assertFalse(pending['pieces'])
                self.assertEqual(pending['questions'],[native_panel.Q])
                x1,y1,x2,y2=pending['reference_focus']
                self.assertTrue(0<x1<x2<1 and .2<y1<y2<.6,pending)
                finished=analyze(im.copy(),text,native_panel.Q+': 56,7 cm',session=session)
        self.assertEqual(finished['overall_mm'],[1240,567,24])
        self.assertFalse(finished['questions'])
        self.assertNotIn('reference_focus',finished)

    def test_conflicting_width_and_hole_have_no_vector_shortcut(self):
        for props in ({'conflicting':True},{'hole':True}):
            with self.subTest(props=props), tempfile.TemporaryDirectory() as tmp:
                im,text,_=self.run_form(tmp,**props)
                self.assertNotIn('forma3d_native_panel',im.info)

    def test_blank_margin_crop_is_bounded_and_cache_is_per_reference(self):
        im=Image.new('RGB',(1800,1200),'white')
        ImageDraw.Draw(im).rectangle((410,340,1100,835),outline='black',width=3)
        crop,box=ocr_frame(im)
        self.assertLess(crop.width,im.width)
        self.assertTrue(.15<box[0]<.25 and .2<box[1]<.33)
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'image.png';im.save(f)
            a,_,_=load_reference(f);b,_,_=load_reference(f);session={}
            with patch('vision.offline_ocr',side_effect=['página anterior','página nova']) as read:
                self.assertEqual(cached_reference_ocr(a,session),'página anterior')
                self.assertEqual(cached_reference_ocr(a.copy(),session),'página anterior')
                self.assertEqual(cached_reference_ocr(b,session),'página nova')
                self.assertEqual(read.call_count,2)

    def test_gui_focus_uses_the_thumbnail_frame(self):
        from app import App
        obj=Mock()
        obj.thumb.width.return_value=300
        obj.thumb.height.return_value=100
        App.reference_focus(obj,[.2,.3,.6,.7])
        obj.ref.delete.assert_called_once_with('cota_foco')
        xy=obj.ref.create_rectangle.call_args.args
        self.assertEqual(xy,(70.,36.,190.,76.))
        obj.ref.create_rectangle.reset_mock()
        App.reference_focus(obj,None)
        obj.ref.create_rectangle.assert_not_called()

    def test_normalized_word_coordinates_stay_in_original_frame(self):
        with fitz.open() as pdf:
            page=pdf.new_page(width=100,height=100)
            page.insert_text((30,40),'123 mm',fontsize=10)
            before=int(positioned_words(page).split(',')[0])
            after=int(positioned_words(page,(.25,.3,.75,.8)).split(',')[0])
            self.assertAlmostEqual(after,250+before*.5,delta=1)

if __name__=='__main__':unittest.main()
