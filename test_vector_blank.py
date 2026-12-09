"""General geometric contract, without a real fixture or fixed values."""
import unittest
import fitz
from vector_blank import extract

class VectorBlankTests(unittest.TestCase):
    def sheet(self, extra=False):
        doc = fitz.open()
        p = doc.new_page(width=600,height=450)
        p.draw_rect((80,60,200,150))
        p.draw_rect((265,60,271,150))
        def line(a,b):
            p.draw_line(a,b)
        def rail(a,b,plane,pad,value):
            if plane=='h':
                line((a,60),(a,pad)); line((b,60),(b,pad)); line((a,pad),(b,pad))
                p.insert_text(((a+b)/2-4,pad-2),str(value),fontsize=6)
            else:
                line((80,a),(pad,a)); line((80,b),(pad,b)); line((pad,a),(pad,b))
                p.insert_text((pad-2,(a+b)/2+5),str(value),fontsize=6,rotate=90)
        rail(80,200,'h',43,400)
        rail(60,150,'v',61,300)
        rail(265,271,'h',43,20)
        if extra:
            rail(80,200,'h',29,401)
        p.insert_text((80,180),'VISTA')
        p.insert_text((265,180),'PERFIL')
        p.insert_text((80,270),'PEÇA SUPERIOR')
        p.insert_text((80,330),'medidas em milímetros')
        self.addCleanup(doc.close)
        return p

    def test_read_only_rounded_nonfabrication_blank(self):
        self.assertEqual(extract(self.sheet()), [('peca superior',(400,300,20))])

    def test_conflicting_full_width_rejected(self):
        self.assertEqual(extract(self.sheet(extra=True)), [])

    def test_pdf_metadata_rotation_keeps_the_cotas(self):
        p = self.sheet()
        for angle in (90, 180, 270):
            with self.subTest(angle=angle):
                p.set_rotation(angle)
                self.assertEqual(extract(p), [('peca superior', (400, 300, 20))])

    def test_rotation_never_resolves_conflicting_cotas(self):
        p = self.sheet(extra=True)
        p.set_rotation(90)
        self.assertEqual(extract(p), [])

    def test_profile_can_be_left_of_the_front_view(self):
        with fitz.open() as doc:
            p = doc.new_page(width=600, height=450)
            p.draw_rect((265, 60, 385, 150))
            p.draw_rect((80, 60, 86, 150))
            for a, b, text in [(265, 385, '420'), (80, 86, '21')]:
                p.draw_line((a, 60), (a, 43))
                p.draw_line((b, 60), (b, 43))
                p.draw_line((a, 43), (b, 43))
                p.insert_text(((a + b) / 2 - 4, 41), text, fontsize=6)
            p.draw_line((385, 60), (408, 60))
            p.draw_line((385, 150), (408, 150))
            p.draw_line((408, 60), (408, 150))
            p.insert_text((406, 110), '315', fontsize=6, rotate=90)
            p.insert_text((265, 180), 'VISTA')
            p.insert_text((80, 180), 'PERFIL')
            p.insert_text((265, 270), 'TAMPO')
            p.insert_text((265, 330), 'cotas em mm')
            self.assertEqual(extract(p), [('tampo', (420, 315, 21))])
