import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import fitz
from native_metric_parts_inventory import entries

HEAD=["N°","Descrição","Comprimento (mm)","Largura (mm)","Espessura (mm)","Quantidade"]
ROWS=[["1","Lateral","450","260","15","2"],["2","Fundo","446","254","2,5","1"]]


def fixture(path, head=HEAD, rows=ROWS, *, cover=False, order=None):
    with fitz.open() as d:
        if cover:
            d.new_page()
        p=d.new_page()
        bx=[35,70,180,280,375,475,570]
        full=[head,*rows]
        if order:
            full=[[r[i] for i in order] for r in full]
        for j,x in enumerate(bx):
            p.draw_line((x,80),(x,80+25*len(full)))
        for j in range(len(full)+1):
            p.draw_line((bx[0],80+25*j),(bx[-1],80+25*j))
        for j,row in enumerate(full):
            for i,v in enumerate(row):
                p.insert_text((bx[i]+4,97+25*j),v,fontsize=8,fontname="hebo")
        d.save(path)


class NativeMetricPartsInventory(unittest.TestCase):
    def test_reordered_columns_cover_and_no_inferred_geometry(self):
        from vision import analyze,load_reference
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"chapas.pdf"
            fixture(p,cover=True,order=[0,1,4,5,3,2])
            image,text,n=load_reference(p,0)
            self.assertEqual(n,2)
            with patch('vision._chat',side_effect=AssertionError('Not an AI task')):
                r=analyze(image,text,"")
        entry,=r["pdf_caption_items"]
        self.assertEqual(r["pieces"],[])
        self.assertIsNone(entry["draft"])
        out=entry["cut_list_unpositioned"]
        self.assertFalse(out["technical_export_allowed"])
        self.assertEqual(out["unit"],"mm")
        self.assertEqual(out["tables"][0]["page"],2)
        self.assertEqual([(x["dimensions_mm"],x["quantity"]) for x in out["tables"][0]["rows"]],
                         [([450,260,15],2),([446,254,2.5],1)])

    def test_missing_unit_bad_quantity_duplicate_code_incomplete_measure_and_trailing_unit(self):
        cases=[
            (["N°","Descrição","Comprimento","Largura (mm)","Espessura (mm)","Quantidade"], ROWS),
            (["N°","Descrição","Comprimento (cm)","Largura (mm)","Espessura (mm)","Quantidade"], ROWS),
            (HEAD,[ROWS[0],[*ROWS[1][:-1],"0"]]),
            (HEAD,[ROWS[0],["1",*ROWS[1][1:]]]),
            (HEAD,[ROWS[0],[*ROWS[1][:4],"",ROWS[1][5]]]),
            (HEAD,[ROWS[0],[*ROWS[1][:4],"2,5 cm",ROWS[1][5]]]),
        ]
        for head,rows in cases:
            with self.subTest(head=head,rows=rows),tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp)/"ambigua.pdf"
                fixture(p,head,rows)
                with fitz.open(p) as d:
                    entry,=entries(d)
                self.assertEqual(entry["cut_list_unpositioned"]["tables"],[])
                self.assertEqual(entry["cut_list_unpositioned"]["unread_pages"],[1])
                self.assertIsNone(entry["cut_list_unpositioned"]["unit"])
                self.assertIsNone(entry["draft"])

    @unittest.skipUnless(os.getenv("FORMA3D_QA_METRIC_AEREO") and os.getenv("FORMA3D_QA_METRIC_GABARITO"),
                         "requires public native manual and independent fixture")
    def test_public_manual_matches_independent_rows_and_sha(self):
        from vision import analyze,load_reference
        p=Path(os.environ["FORMA3D_QA_METRIC_AEREO"])
        g=json.loads(Path(os.environ["FORMA3D_QA_METRIC_GABARITO"]).read_text(encoding="utf8"))
        self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),g["sha256"])
        for start in (0,1):
            im,txt,_=load_reference(p,start)
            with patch('vision._chat',side_effect=AssertionError('Local native reading')):
                answer=analyze(im,txt,"")
            entry,=answer["pdf_caption_items"]
            table,=entry["cut_list_unpositioned"]["tables"]
            self.assertEqual(table["page"],g["page"])
            self.assertEqual([[x["number"],x["name"],*x["dimensions_mm"],x["quantity"]] for x in table["rows"]],g["rows"])
            self.assertIsNone(entry["draft"])
            self.assertEqual(answer["pieces"],[])

    def test_unlabeled_column_ids_never_acquire_units(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"campos.pdf"
            fixture(p, ["N°","Descrição","M1","M2","M3","Quantidade"],ROWS)
            with fitz.open(p) as d:
                page=d[0]
                page.insert_text((35,60),"Lista de peças")
                entry,=entries(d)
        self.assertIsNone(entry["draft"])
        self.assertIsNone(entry["cut_list_unpositioned"]["unit"])
        self.assertEqual(entry["cut_list_unpositioned"]["tables"],[])

    def test_prose_with_dimensions_terms_does_not_capture_an_unrelated_drawing(self):
        with fitz.open() as d:
            p=d.new_page()
            p.insert_text((35,80),"Descrição do produto: comprimento, largura, espessura e quantidade.")
            p.insert_text((35,110),"Este desenho não contém uma tabela de peças.")
            self.assertEqual(entries(d),[])

    def test_long_bundle_requires_explicit_page_without_combining_other_items(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"produtos.pdf"
            small=Path(tmp)/"uma-tabela.pdf"
            fixture(small)
            with fitz.open() as big,fitz.open(small) as short:
                for i in range(23):
                    if i in (4,17):
                        big.insert_pdf(short)
                    else:
                        big.new_page()
                big.save(path)
            with fitz.open(path) as d:
                self.assertEqual(entries(d),[])
                self.assertEqual(entries(d,0),[])
                e,=entries(d,17)
                report=e["cut_list_unpositioned"]
                self.assertTrue(report["selected_page_only"])
                self.assertEqual([t["page"] for t in report["tables"]],[18])
                self.assertEqual(len(report["tables"][0]["rows"]),2)
                self.assertIsNone(e["draft"])

    def test_separate_lists_in_short_pdf_are_not_summed_or_mixed(self):
        with tempfile.TemporaryDirectory() as tmp:
            first=Path(tmp)/"A.pdf"
            second=Path(tmp)/"B.pdf"
            fixture(first)
            fixture(second,rows=[ROWS[0],[*ROWS[1][:-1],"9"]])
            with fitz.open() as d,fitz.open(first) as a,fitz.open(second) as b:
                d.new_page()
                d.insert_pdf(a)
                d.insert_pdf(b)
                cover,=entries(d,0)
                self.assertEqual(cover["cut_list_unpositioned"]["tables"],[])
                self.assertEqual(cover["cut_list_unpositioned"]["available_pages"],[2,3])
                chosen,=entries(d,2)
                self.assertIn("11 chapas listadas",chosen["status"])
                self.assertEqual([t["page"] for t in chosen["cut_list_unpositioned"]["tables"]],[3])

    @unittest.skipUnless(os.getenv("FORMA3D_QA_METRIC_ITM"),"requires public ITM bundle")
    def test_real_trilingual_bundle_detected_but_footer_overprint_blocks_table(self):
        with fitz.open(os.environ["FORMA3D_QA_METRIC_ITM"]) as doc:
            self.assertGreater(len(doc),20)
            entry,=entries(doc,3)
            report=entry["cut_list_unpositioned"]
            self.assertTrue(report["selected_page_only"])
            self.assertEqual(report["unread_pages"],[4])
            self.assertEqual(report["tables"],[])
            self.assertIsNone(entry["draft"])
