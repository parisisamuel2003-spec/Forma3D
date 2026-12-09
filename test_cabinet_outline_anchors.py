import unittest
from unittest.mock import patch
import fitz
from cabinet_outline_anchors import _same_scale, inspect, rails, reference_entries


class OutlineAnchorsTests(unittest.TestCase):
    def geometry(self, label=''):
        d=fitz.open()
        self.addCleanup(d.close)
        p=d.new_page(width=850,height=700)
        for x,y,s in [(90,282,'PLANTA BAIXA'),(360,282,'CORTE B'),(90,568,'VISTA FRONTAL')]:
            p.insert_text((x,y),s,fontsize=15)
        if label:
            p.insert_text((600,610),label,fontsize=12)
        color=(1,.50,0)
        for a,b,axis in [((120,212),(200,212),0),((100,125),(100,177.5),1),
                         ((375,125),(375,199),1),((105,430),(105,504),1)]:
            p.draw_line(a,b,color=color)
            for x,y in (a,b):
                p.draw_line((x-1.1,y-1.1),(x+1.1,y+1.1),color=color)
                c=(x,y-12) if axis==0 else (x+12,y)
                d=(x,y+1.1) if axis==0 else (x-1.1,y)
                p.draw_line(c,d,color=color)
        # This longer annotation is not a rail: it has no diagonal marks.
        p.draw_line((120,225),(245,225),color=color)
        return p

    def stub_ocr(self, conflict=False):
        def read(page,rail,tess,z,side):
            axis,a,b=rail
            length=round(abs(a[axis]-b[axis]),2)
            text={80:'0.80',52.5:'0.525',74:'0.74'}[length]
            if conflict and a[0]>300:
                text='0.84'
            return text,(1,1,2,2)
        return read

    def test_ticks_are_required_and_axes_need_a_unit(self):
        p=self.geometry()
        self.assertEqual(len(list(rails(p))),4)
        with patch('cabinet_outline_anchors._read',side_effect=self.stub_ocr()):
            r=inspect(p,None)
            self.assertTrue(r['question'])
            self.assertFalse(r['mm'])
            self.assertEqual(reference_entries(r,'cm'),[])
            item,=reference_entries(r,'m')
            self.assertEqual(item['draft']['model']['overall_mm'],[800,525,740])

    def test_explicit_unit_and_height_conflict(self):
        p=self.geometry('Cotas em metros')
        with patch('cabinet_outline_anchors._read',side_effect=self.stub_ocr()):
            self.assertEqual(inspect(p,None)['mm'],{'largura':800,'profundidade':525,'altura':740})
            self.assertIsNone(inspect(p,None,confirmed_unit='cm'))
        with patch('cabinet_outline_anchors._read',side_effect=self.stub_ocr(conflict=True)):
            self.assertIsNone(inspect(p,None))

    def test_scale_is_only_a_consistency_guard(self):
        self.assertTrue(_same_scale([(80,'0.8'),(52.5,'0.525'),(74,'0.74')]))
        self.assertFalse(_same_scale([(80,'0.8'),(52.5,'0.35'),(74,'0.74')]))
