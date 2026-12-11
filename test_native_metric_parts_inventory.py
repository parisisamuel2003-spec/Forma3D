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


def trilingual_fixture(page, *, x=25, y=28, scale=1, header=None, unit="mm",
                       hardware=True, modes=None, fork_only=False, repeat=False, qty="1"):
    """A ruled cut list with a shared border beside another ruled table."""
    labels=["N°","CÓDIGO\nCODE\nCÓDIGO","DESCRIÇÃO\nDESCRIPTION\nDESCRIPCIÓN",
            f"DIMENSÃO ({unit})\nDIMENSION ({unit})\nDIMENSIÓN ({unit})",
            "MATERIAL\nRAW MATERIAL\nMATERIA PRIMA","QUANTIDADE\nQUANTITY\nCANTIDAD"]
    axes=header or ["COMP.\nLEN.\nLON.","LARG.\nWID.\nANC.","EPS\nDEP\nESP"]
    bx=[0,24,63,214,260,313,360,430,496,590,640]
    rows=[["1","BC01","Lateral","460","230","15","MDF","2"],
          ["2","BC02","Fundo","430","170","2,5","HDF",qty]]
    modes=modes if modes is not None else [
        ("OPÇÃO CLARA / OPTION LIGHT / OPCIÓN CLARA",["3","BC03","Porta clara","440","220","15","MDF","1"]),
        ("OPÇÃO ESCURA / OPTION DARK / OPCIÓN OSCURA",["4","BC04","Porta escura","450","220","15","_","1"]),
    ]
    def line(a,b,c,d):
        page.draw_line((x+a*scale,y+b*scale),(x+c*scale,y+d*scale),width=.35*scale)
    def writing(a,b,value):
        for n,v in enumerate(value.splitlines()):
            page.insert_text((x+(a+2)*scale,y+(b+9*n)*scale),v,fontsize=7*scale)
    def layout(top):
        first=top+68
        end=first+19*(len(rows)+2*len(modes))
        line(0,top,bx[8],top)
        line(0,first,bx[8],first)
        line(bx[3],top+35,bx[6],top+35)
        for a in [0,1,2,3,6,7,8]:
            line(bx[a],top,bx[a],first)
        for a in [4,5]:
            if not fork_only:
                line(bx[a],top+35,bx[a],first)
        for a,v in zip((0,1,2,3,6,7),labels):
            writing(bx[a],top+13,v)
        for a,v in zip((3,4,5),axes):
            writing(bx[a],top+44,v)
        body=[*rows,*(r for label,setting in modes for r in (label,setting))]
        for i,row in enumerate(body):
            y0=first+19*i
            line(0,y0+19,bx[8],y0+19)
            if isinstance(row,str):
                line(0,y0,0,y0+19)
                line(bx[8],y0,bx[8],y0+19)
                writing(0,y0+12,row)
            else:
                for j in range(9):
                    line(bx[j],y0,bx[j],y0+19)
                for j,value in enumerate(row):
                    writing(bx[j],y0+12,value)
        if hardware:
            # Ascending/nonmatching heights exercise the grid separation,
            # and dimensions from the fittings are not part dimensions.
            for yy in (top,top+37,top+81,end):
                line(bx[8],yy,bx[-1],yy)
            for j in (9,10):
                line(bx[j],top,bx[j],end)
            writing(bx[8],top+13,"FERRAGEM 3050")
            writing(bx[9],top+13,"QTD 98")
            writing(bx[8],top+64,"PARAFUSO 6X90")
        return end
    end=layout(0)
    if repeat:
        layout(end+26)


class NarrowTrilingualTables(unittest.TestCase):
    def test_options_and_fittings_share_border_without_summing(self):
        for shift,scale in ((25,1),(94,.87),(60,1.12)):
            with self.subTest(shift=shift,scale=scale),fitz.open() as doc:
                p=doc.new_page(width=860,height=700)
                trilingual_fixture(p,x=shift,y=81,scale=scale)
                assert any(t.col_count>8 for t in p.find_tables(strategy="lines").tables)
                [e]=entries(doc)
                r=e["cut_list_unpositioned"]
                [table]=r["tables"]
                self.assertIs(r["technical_export_allowed"],False)
                self.assertIsNone(e["draft"])
                self.assertEqual([x["number"] for x in table["rows"]],[1,2])
                self.assertEqual(table["rows"][1]["dimensions_mm"],[430,170,2.5])
                self.assertEqual(table["rows"][1]["material"],"HDF")
                self.assertEqual([x["rows"][0]["number"] for x in table["variants"]],[3,4])
                self.assertIsNone(table["variants"][1]["rows"][0]["material"])
                self.assertNotIn("3050",e["note"])
                self.assertNotIn("PARAFUSO",e["note"])
                self.assertNotIn("chapas listadas",e["status"])

    def test_reordered_explicit_subcolumns_are_not_guessed(self):
        with fitz.open() as doc:
            p=doc.new_page(width=720,height=540)
            trilingual_fixture(p,header=["LARG.\nWID.\nANC.","COMP.\nLEN.\nLON.","EPS\nDEP\nESP"],modes=[])
            [e]=entries(doc)
        [table]=e["cut_list_unpositioned"]["tables"]
        self.assertEqual(table["rows"][0]["dimensions_mm"],[230,460,15])

    def test_unknown_headings_rulings_and_overprint_are_diagnostic(self):
        variants=[
            dict(header=["LE.\nA\nA","LA.\nB\nB","EP.\nC\nC"]),
            dict(header=["COMP.\nLEN.\nLON.","COMP.\nLEN.\nLON.","EPS\nDEP\nESP"]),
            dict(unit="cm"),dict(fork_only=True),dict(qty="1 9"),
            dict(repeat=True),
            dict(modes=[("TEXTO SEM OPÇÃO",["5","AA","Frente","20","12","15","MDF","2"])]),
            dict(modes=[("OPÇÃO AQUI / OPTION HERE / OPCIÓN AQUÍ",["1","AA","Frente","20","12","15","MDF","2"])]),
        ]
        for choice in variants:
            with self.subTest(choice=choice),fitz.open() as doc:
                p=doc.new_page(width=800,height=850)
                trilingual_fixture(p,**choice)
                [e]=entries(doc)
                self.assertEqual(e["cut_list_unpositioned"]["unread_pages"],[1])
                self.assertEqual(e["cut_list_unpositioned"]["tables"],[])
                self.assertIsNone(e["draft"])

    @unittest.skipUnless(os.getenv("FORMA3D_QA_METRIC_SPAZIO") and os.getenv("FORMA3D_QA_METRIC_SPAZIO_GABARITO"),
                         "requires public manual and independently transcribed checks")
    def test_real_spazio_options_match_independent_gabarito_through_offline_entry_point(self):
        from vision import analyze,load_reference
        p=Path(os.environ["FORMA3D_QA_METRIC_SPAZIO"])
        g=json.loads(Path(os.environ["FORMA3D_QA_METRIC_SPAZIO_GABARITO"]).read_text(encoding="utf8"))
        self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),g["sha256"])
        def comparable(rows):
            return [[r["number"],*r["dimensions_mm"],r["quantity"],r["material"]] for r in rows]
        for chosen in (0,1):
            im,txt,_=load_reference(p,chosen)
            with patch("vision._chat",side_effect=AssertionError("No AI should be needed")):
                out=analyze(im,txt,"")
            [entry]=out["pdf_caption_items"]
            report=entry["cut_list_unpositioned"]
            [table]=report["tables"]
            self.assertEqual(report["unread_pages"],[])
            self.assertEqual(table["page"],g["page"])
            self.assertEqual(comparable(table["rows"]),g["common"])
            self.assertEqual([comparable(b["rows"]) for b in table["variants"]],g["options"])
            for hardware in g["hardware_exclusions_checked"]:
                self.assertNotIn(hardware.casefold(),entry["note"].casefold())
            self.assertIs(report["technical_export_allowed"],False)
            self.assertEqual(out["pieces"],[])
            self.assertIsNone(entry["draft"])
