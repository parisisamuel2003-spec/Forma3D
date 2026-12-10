"""Variable-size fixture, plus opt-in real PDF/UI/SKP integration."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from engine import parse_geometry
import stock_bookcase_review as stock
import vision

# Deliberately different nominal dimensions from the public acceptance plan.
CUT = '''
Bookcase Directions
One sheet of 3/4" high grade plywood, measuring 4' x 8'
One sheet of 1/8" fiberboard or plywood backing, measuring 4' x 8'
Scrap plywood to make two 11" x 8" spacers
Four bookcases can be cut from one 4' x 8' sheet of plywood.
Six back pieces can be cut from one 4' x 8' sheet of backing material.
Make first cut length-wise through 3/4" plywood 19 7/8" from edge. This will
result in one 19 7/8" x 96" strip and one 28" x 96" strip.
From the 19 7/8" strip, cut ten pieces, each measuring 7"-wide for shelves.
From the 28" strip, cut two more 19 7/8" x 7" pieces for shelves.
From the remaining 28" strip, cut eight pieces, each measuring 8"-wide for side panels.
Cut length-wise through backing material 21" from edge. This will result in
one 21" x 96" strip and one 26 7/8" x 96" strip.
From the 21" strip, cut three pieces, each measuring 26 7/8".
From the 26 7/8" strip, cut three pieces, each measuring 21".
'''
STOCK = '''
Lumber Cut Sheet
Shelves & Side Panels:
4' x 8' sheet of 3/4" high grade plywood (1/8" allowed for saw blade)
Backs:
4' x 8' sheet of 1/8" fiberboard or plywood
'''
PREP = '''
Prepare to Assemble: drill pairs of pilot holes:
Top: 24 5/8" from bottom
Middle: 12 7/8" from bottom
Bottom: 1 1/8" from bottom
Cut two pieces of 8" scrap lumber 11" long to be used as shelf spacers.
'''
ASM = '''
Bookcase Assembly
Two side panels and three shelves in between. Temporarily place the top shelf
flush with the bottom of the side panels to space the bottom shelf 3/4"
off the ground. Position middle shelf by lining up 11" spacers along inside
surfaces of side panels, with ends against bottom shelf.
Relocate 11" spacers above middle shelf to determine top shelf position.
Apply glue along back edges of side panels and shelves. Line up top edge of
back with tops of side panels.
'''
PAGE_TEXTS = ("cover", CUT, STOCK, "alternative cutting guide for pine; 22 in.", PREP, ASM)
LABEL = 'Some sketch\nFlush Back with Top     11"\n\nCentered - Left & Right'
DIMENSIONS = [542.925,206.375,711.2]


class StockBookcaseTests(unittest.TestCase):
    def make(self, sheets=PAGE_TEXTS, label=LABEL):
        return stock._assemble(list(map(stock._text,sheets)),lambda _:label)

    def test_reordered_pages_and_different_dimensions(self):
        sheets = tuple(reversed(PAGE_TEXTS))
        model = self.make(sheets)
        self.assertEqual(model["overall_mm"],DIMENSIONS)
        self.assertEqual(model["source_pages"],dict(cuts=5,stock=4,spacers=2,back_label=2,assembly=1))
        self.assertIs(model["technical_export_allowed"],False)
        _,pieces,questions,_ = parse_geometry(model)
        self.assertEqual(questions,[])
        self.assertEqual(len(pieces),6)
        self.assertEqual([tuple(p.xyz) for p in pieces],
            [(0,0,0),(523.875,0,0),(19.05,25.4,19.05),(19.05,25.4,317.5),
             (19.05,25.4,615.95),(4.7625,203.2,28.575)])
        self.assertEqual(tuple(pieces[2].size),(504.825,177.8,19.05))

    def test_incomplete_conflicting_or_unsupported_never_creates_geometry(self):
        substitutions = (
            (1,CUT.replace('ten pieces','eleven pieces')),
            (1,CUT.replace('shelves.\nFrom the remaining','shelves.\nFrom the 28" strip, cut three more 19 7/8" x 7" pieces for shelves.\nFrom the remaining')),
            (1,CUT.replace('7" pieces for shelves','6" pieces for shelves')),
            (2,STOCK.replace('1/8" allowed','1/4" allowed')),
            (4,PREP.replace('24 5/8"','25 1/8"')),
            (5,ASM.replace('lining up 11"', 'lining up 12"')),
            (5,ASM.replace('glue along back edges of side panels and shelves','glue to sides only')),
            (5,'page omitted'),
        )
        for i,value in substitutions:
            with self.subTest(page=i,value=value[:30]):
                pages = list(PAGE_TEXTS)
                pages[i] = value
                with self.assertRaises(ValueError):
                    self.make(pages)
        for label in ('',LABEL.replace('Centered','Not centered'),LABEL.replace('Flush','Not flush')):
            with self.subTest(label=label),self.assertRaises(ValueError):
                self.make(label=label)

    def test_no_raster_call_for_unrelated_or_bad_cut_list(self):
        class Page:
            rotation = 0
            def __init__(self,s): self.s = s
            def get_text(self): return self.s
        class Doc(list):
            needs_pass = False
        reader = Mock(side_effect=AssertionError("must not OCR"))
        self.assertEqual(stock.entries(Doc(Page("other") for _ in range(7)),reader),[])
        doc = Doc(map(Page,PAGE_TEXTS))
        doc[2] = Page(STOCK.replace('1/8" allowed','1/4" allowed'))
        item, = stock.entries(doc,reader)
        self.assertTrue(item["bookcase_unverified"])
        self.assertIsNone(item["draft"])
        reader.assert_not_called()


    @unittest.skipUnless(os.environ.get("FORMA3D_TESSDATA"), "requires local English OCR")
    def test_generated_pdf_with_a_raster_back_label(self):
        import fitz
        with (TemporaryDirectory() as folder, fitz.open() as doc,
              fitz.open() as raster_source):
            label = raster_source.new_page(width=410,height=120)
            label.insert_text((45,45),"Flush Back with Top",fontsize=24)
            label.insert_text((45,85),"Centered - Left & Right",fontsize=24)
            pix = label.get_pixmap(matrix=fitz.Matrix(3,3))
            for i,t in enumerate(PAGE_TEXTS):
                page=doc.new_page()
                for j,line in enumerate(t.strip().splitlines()):
                    page.insert_text((35,45+j*20),line,fontsize=10)
                if i==4:
                    page.insert_image(fitz.Rect(100,400,510,520),pixmap=pix)
                    self.assertNotIn("Centered",page.get_text())
            path = Path(folder)/"volume_de_revisao.pdf"
            doc.save(path)
            im,txt,_ = vision.load_reference(path)
        with patch("vision._chat",side_effect=AssertionError("must stay offline")):
            result = vision.analyze(im,txt,"")
        entry, = result["pdf_caption_items"]
        self.assertEqual(entry.get("bookcase_review",{}).get("overall_mm"),DIMENSIONS,entry["note"])


@unittest.skipUnless(os.environ.get("FORMA3D_QA_STOCK_BOOKCASE"), "requires the original public PDF and local English OCR")
class PublicStockBookcaseTests(unittest.TestCase):
    def test_import_review_confirmation_and_export(self):
        from app import App, caption_route
        from openskp import SkpFile
        source = os.environ["FORMA3D_QA_STOCK_BOOKCASE"]
        image,text,_ = vision.load_reference(source)
        self.assertTrue(caption_route(image))
        with patch.object(vision,'_chat',side_effect=AssertionError("must stay offline")) as chat:
            result = vision.analyze(image,text,'')
        chat.assert_not_called()
        self.assertEqual(result['pieces'],[])
        entry, = result['pdf_caption_items']
        self.assertEqual(entry['bookcase_review']['overall_mm'],[546.1,206.375,708.025])

        s=SimpleNamespace(analysis_revision=2,busy=False,error=Mock(),clear_questions=Mock(),
            show_detail_actions=Mock(),questions_panel=None,details_actions=None,status=Mock(),
            note=Mock(),ai_btn=Mock(),progress_finish=Mock(),reference_focus=Mock(),confirm=Mock(),render=Mock())
        s.clear_model=lambda: App.clear_model(s)
        s.show_visual_draft=lambda d,r: App.show_visual_draft(s,d,r)
        buttons={}
        menu=Mock()
        menu.current.return_value=0

        def button(*args,**kwargs):
            b=Mock(**{"invoke.side_effect":kwargs["command"]})
            buttons[kwargs["text"]]=b
            return b

        with (TemporaryDirectory() as folder,patch("app.ttk.Label"),
              patch("app.ttk.Combobox",return_value=menu),
              patch("app.ttk.Button",side_effect=button),
              patch("app.messagebox.askyesno",side_effect=[False,True,True]) as confirm,
              patch("app.messagebox.showinfo"),
              patch("app.filedialog.askdirectory",return_value=folder) as choose):
            App.show_pdf_caption_items(s,[entry],s.analysis_revision)
            save,=[b for name,b in buttons.items() if name.startswith("Salvar")]
            save.configure.assert_called_with(text="Salvar estante para revisão (.skp)")
            self.assertEqual(len(s.parts),6)
            App.export(s)
            s.error.assert_called_once_with("A prévia parcial não pode ser exportada como modelo técnico.")
            save.invoke()  # user declines
            choose.assert_not_called()
            save.invoke()
            file,=Path(folder).glob("*.skp")
            self.assertIn("NAO_FABRICAR",file.name)
            self.assertIn("seis chapas nominais",confirm.call_args.args[1])
            m=SkpFile.open(str(file)).parse()
            self.assertEqual(len(m.root.instances),6)
            self.assertEqual(len({i.ref_idx for i in m.root.instances}),6)
            before=file.read_bytes()
            save.invoke()  # a distinct name, never overwrite the first output
            self.assertEqual(len(list(Path(folder).glob("*.skp"))),2)
            self.assertEqual(file.read_bytes(),before)
            s.analysis_revision+=1
            save.invoke()
            self.assertEqual(choose.call_count,2)

    def test_ocr_unavailable_retains_diagnostic(self):
        with patch.object(vision,"_english_pdf_ocr",side_effect=RuntimeError("no OCR here")):
            image,text,_=vision.load_reference(os.environ["FORMA3D_QA_STOCK_BOOKCASE"])
        with patch.object(vision,"_chat",side_effect=AssertionError("do not guess")):
            result=vision.analyze(image,text,"")
        entry,=result["pdf_caption_items"]
        self.assertTrue(entry["bookcase_unverified"])
        self.assertIsNone(entry["draft"])
        self.assertEqual(result["pieces"],[])


if __name__=="__main__":
    unittest.main()
