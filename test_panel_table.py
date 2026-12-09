"""Tests with independent, synthetic lists and physical column anchors."""
import unittest
import fitz
from panel_table import extract,entries


class PanelTableTests(unittest.TestCase):
    def sheet(self, unit='Medidas em mm', conflict=False):
        d=fitz.open()
        self.addCleanup(d.close)
        p=d.new_page(width=595,height=700)
        p.insert_text((20,45),'Lista de peças')
        p.insert_text((20,65),unit)
        for x,t in [(30,'Código'),(90,'Quant.'),(185,'Descrição'),(270,'Comprimento'),(360,'Largura'),(421,'Espessura')]:
            p.insert_text((x,90),t,fontsize=10)
        rows=[('TAMPO','536','412','18'),('FUNDO DE GAVETA','361','348','2,5'),('PRATELEIRA','342','245','12')]
        if conflict:
            rows.append(('PRATELEIRA','349','245','12'))
        def put(row,y):
            for x,t in zip((35,100,170,291,368,439),('4058','2',*row)):
                p.insert_text((x,y),t,fontsize=10)
        for i,row in enumerate(rows):
            put(row,110+i*18)
        put(('PARAFUSO','301','250','5'),210)
        p.insert_text((20,244),'Lista de ferragens')
        put(('PORTA','300','240','10'),270)
        return p

    def test_rows_use_table_columns_and_never_hardware_section(self):
        p=self.sheet()
        got=extract(p,p.get_text())
        self.assertEqual([(t,d) for t,d,r in got],
                         [('TAMPO',(536,412,18)),('FUNDO DE GAVETA',(361,348,2.5)),('PRATELEIRA',(342,245,12))])
        self.assertTrue(all(0<r[0]<r[2]<1 and 0<r[1]<r[3]<1 for _,_,r in got))

    def test_conflicting_duplicate_name_is_not_exported(self):
        p=self.sheet(conflict=True)
        self.assertEqual([x[0] for x in extract(p,p.get_text())],['TAMPO','FUNDO DE GAVETA'])

    def test_missing_wrong_or_mixed_units_cannot_emit_mm(self):
        for unit in ('Medidas em cm','medidas','Medidas em mm e dimensões (cm)'):
            p=self.sheet(unit)
            self.assertEqual(entries(p,p.get_text()),[])

    def test_metadata_rotation_repositions_the_highlight(self):
        p=self.sheet()
        a=entries(p,p.get_text())
        p.set_rotation(90)
        b=entries(p,p.get_text())
        self.assertTrue(b)
        self.assertEqual([x['label'] for x in a],[x['label'] for x in b])
        self.assertNotEqual(a[0]['focus'],b[0]['focus'])
