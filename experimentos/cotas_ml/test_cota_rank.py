import json
from pathlib import Path
import unittest
import fitz
from cota_rank import Label,Line,features,rank
from cota_pdf_probe import report
MODEL=json.loads(Path(__file__).with_name('cota_rank_model.json').read_text())

class CotaRankTest(unittest.TestCase):
    def check_pdf(self,rotated=False):
        with fitz.open() as d:
            p=d.new_page()
            if rotated:
                a,b=(200,100),(200,330)
                ticks=[((196,96),(204,104)),((196,326),(204,334))]
                p.insert_text((191,255),'600 mm',fontsize=14,rotate=90)
                p.draw_line((190,159),(190,295))
            else:
                a,b=(110,210),(350,210)
                ticks=[((106,206),(114,214)),((346,206),(354,214))]
                p.insert_text((207,204),'600 mm',fontsize=14)
                p.draw_line((160,197),(316,197))
            p.draw_line(a,b)
            for u,v in ticks:p.draw_line(u,v)
            dd=report(p,MODEL)
            self.assertEqual(len(dd),1)
            self.assertFalse(dd[0]['can_modify_model'])
            expected=dd[0]['rail']
            self.assertIsNotNone(expected,dd)
            self.assertEqual((expected['x1'],expected['y1']),a)
            self.assertEqual((expected['x2'],expected['y2']),b)
            self.assertEqual(expected['ends'],2)

    def test_vector_pdf_horizontal(self):
        self.check_pdf()

    def test_vector_pdf_rotated(self):
        self.check_pdf(rotated=True)

    def test_ambiguous_twins_are_not_assigned(self):
        item=Line(0,10,120,10,2)
        self.assertIsNone(rank(Label(55,0,12,0),[item,item],MODEL))
        self.assertIsNone(rank(Label(55,0,12,0),[item],MODEL))

    def test_no_automatic_model_change(self):
        self.assertFalse(MODEL['enabled'])
        with fitz.open() as d:
            p=d.new_page()
            p.insert_text((120,170),'Pagina 18')
            self.assertEqual(report(p,MODEL),[])

    def test_features_invariant_to_line_endpoint_order(self):
        lab=Label(47,22,12,0)
        x=features(lab,Line(0,10,120,10,2));y=features(lab,Line(120,10,0,10,2))
        self.assertEqual(x,y)

if __name__=='__main__':unittest.main()
