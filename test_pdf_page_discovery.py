"""PDF page discovery preserves manual control when evidence is ambiguous."""
import tempfile
from pathlib import Path
import unittest
import fitz
from vision import unique_parts_table_page


class PageDiscoveryTests(unittest.TestCase):
    def pdf(self, pages):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p=Path(tmp.name)/'drawing.pdf'
        with fitz.open() as doc:
            for content in pages:
                page=doc.new_page(width=595,height=740)
                page.insert_text((20,45),'Lista de peças' if content else 'Capa')
                if content:
                    page.insert_text((20,65),'Medidas em mm')
                    page.insert_text((20,400),'Confira as bordas das chapas antes de revisar as medidas e desenhar o conjunto completo')
                    for x,t in [(185,'Descrição'),(270,'Comprimento'),(360,'Largura'),(421,'Espessura')]:
                        page.insert_text((x,90),t,fontsize=10)
                    for y,row in [(110,('TAMPO','536','412','18')),(128,('PRATELEIRA','342','245','12'))]:
                        for x,t in zip((170,291,368,439),row):
                            page.insert_text((x,y),t,fontsize=10)
            doc.save(p)
        return p

    def test_unique_later_page(self):
        self.assertEqual(unique_parts_table_page(self.pdf([False,False,True])),3)

    def test_multiple_later_pages_are_not_chosen_silently(self):
        self.assertIsNone(unique_parts_table_page(self.pdf([False,True,True])))

    def test_document_without_parts_stays_at_start(self):
        self.assertIsNone(unique_parts_table_page(self.pdf([False,False])))

    def test_long_document_stays_manual(self):
        self.assertIsNone(unique_parts_table_page(self.pdf([False]*16+[True])))
