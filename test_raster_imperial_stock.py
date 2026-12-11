from fractions import Fraction
from io import BytesIO

import fitz
import os
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from PIL import Image
import raster_imperial_stock as stock
import vision


def _word(x,y,word):
    return (x,y-.007,x+.007*len(word),y+.007,word)


def fixture(rows, *, labels=("PART","NAME","QTY.","MATERIAL","TH X W X L"), shift=0):
    words=[_word(.045,.042,"CUTTING"),_word(.115,.042,"LIST")]
    cols=(.05,.18,.41,.50,.69)
    for x,phrase in zip(cols,labels):
        words+=_split_words(x,.079,phrase)
    for i,row in enumerate(rows):
        y=.123+.037*i+shift
        for x,field in zip(cols,row):
            words+=_split_words(x,y,field)
    return words


def _split_words(x,y,phrase):
    tokens=[]
    for token in phrase.split():
        tokens.append(_word(x,y,token))
        x+=.008*len(token)+.007
    return tokens


ROWS=[
    ("M1","Side","12","Birch",'1/2" x 5-1/4" x 19-1/4" (A)'),
    ("M2","Bottom","12","Birch plywood",'1/4" x 19-3/8" x 24-3/8"'),
    ("M3","Face","3","Birch",'3/4" x 7-11/16" x 24-7/8"'),
]


class CompareRasterStock(unittest.TestCase):
    def test_inch_order_units_and_note_are_exact(self):
        report=stock.compare(fixture(ROWS),fixture(ROWS,shift=.001))
        a,b,c=report['rows']
        self.assertEqual(a['twl_mm'],[12.7,133.35,488.95])
        self.assertEqual(a['footnote'],'A')
        self.assertEqual(b['twl_mm'],[6.35,492.125,619.125])
        self.assertEqual(c['twl_mm'],[19.05,195.2625,631.825])
        self.assertFalse(report['technical_export_allowed'])

    def test_dimensions_case_missing_unit_quantity_or_note_need_agreement(self):
        for index,value in ((2,'2'),(4,'1/2 x 5-1/4" x 19-1/4" (A)'),
                            (4,'1/2" x 5-5/4" x 19-1/4" (A)'),
                            (4,'1/2" x 5-1/4" x 19-1/4" (B)'),
                            (4,'1/2" x 5-1/4" x 19-7/16" (A)')):
            with self.subTest(index=index,value=value):
                row=list(ROWS[0]);row[index]=value
                out=stock.compare(fixture(ROWS),fixture([row,*ROWS[1:]]))
                self.assertEqual([r['code'] for r in out['rows']],['M2','M3'])
                self.assertEqual(out['aprox_linhas_para_revisar'],1)

    def test_duplicate_codes_or_moved_row_do_not_get_inferred(self):
        out=stock.compare(fixture(ROWS),fixture([ROWS[0],ROWS[0],ROWS[2]]))
        self.assertEqual([r['code'] for r in out['rows']],['M3'])
        moved=stock.compare(fixture(ROWS),fixture(ROWS,shift=.014))
        self.assertFalse(moved['rows'])

    def test_unknown_order_or_repeated_header_abstains(self):
        a=fixture(ROWS)
        self.assertIsNone(stock.compare(a,fixture(ROWS,labels=("PART","NAME","QTY","MATERIAL","W x T x L"))))
        b=a+[(_word(x,.405,s)) for x,s in zip((.05,.18,.41,.50,.69),("PART","NAME","QTY","MATERIAL","THXWXL"))]
        self.assertIsNone(stock.compare(a,b))
        self.assertFalse(stock.interested("Cutting list from another page"))

    def test_wide_gaps_and_damaged_qty_only_trigger_a_strict_check(self):
        heading='CUTTING LIST'+' '*4200+'PART NAME ary. MATERIAL TH X W X L M1 1/2" x 5" x 12"'
        self.assertFalse(stock.interested(heading))
        self.assertTrue(stock.header_hint(heading))
        self.assertFalse(stock.header_hint(heading.replace("TH X W X L","W X TH X L")))
        self.assertFalse(stock.header_hint(heading.replace("CUTTING LIST","STOCK PHOTO")))
        self.assertFalse(stock.header_hint("Cutting list | parts | qty | thick materials"))
        self.assertFalse(stock.header_hint("CUTTING LIST PART NAME QTY. MATERIAL TH X W X L M1 19 x 215 x 500 mm"))
        self.assertFalse(stock.header_hint('CUTTING LIST 700 mm PART NAME QTY. MATERIAL TH X W X L M1 19 x 215 x 500'))
        expected=fixture(ROWS)
        damaged=fixture(ROWS,labels=("PART","NAME","ary.","MATERIAL","TH X W X L"))
        self.assertIsNone(stock.compare(expected,damaged))
        self.assertIsNone(stock.compare(damaged,damaged))

    def test_recovery_uses_hint_without_relaxing_quantity_or_export(self):
        img=Image.new("RGB",(920,1200),"white")
        img.info["forma3d_imperial_table_hint"]=True
        title="general output clipped before headers"
        quantities=fixture(ROWS)
        changed=list(ROWS[0]); changed[2]="13"
        altered=fixture([changed,*ROWS[1:]])
        with patch('vision.offline_ocr',return_value=title), \
             patch.object(stock,'_words',side_effect=[quantities,altered]), \
             patch.object(Path,'is_file',return_value=True), \
             patch('vision._chat',side_effect=AssertionError('no AI')) as ai:
            result=vision.analyze(img,'','')
        self.assertEqual(ai.call_count,0)
        self.assertFalse(result['pieces'])
        [item]=result['pdf_caption_items']
        report=item['cut_list_unpositioned']
        self.assertEqual([x['code'] for x in report['rows']],['M2','M3'])
        self.assertFalse(report['technical_export_allowed'])

    def test_unreadable_stock_list_advises_original_without_ai_geometry(self):
        img=Image.new("RGB",(920,1200),"white")
        title='CUTTING LIST PART NAME ary. MATERIAL TH X W X L M1 1/2" x 5" x 12"'
        left=fixture(ROWS)
        unreadable=fixture(ROWS,labels=("PART","NAME","ary.","MATERIAL","TH X W X L"))
        with patch('vision.offline_ocr',return_value=title), \
             patch.object(stock,'_words',side_effect=[left,unreadable]), \
             patch.object(Path,'is_file',return_value=True), \
             patch('vision._chat',side_effect=AssertionError('no AI')) as ai:
            result=vision.analyze(img,'','')
        self.assertEqual(ai.call_count,0)
        self.assertFalse(result['pieces'])
        [item]=result['pdf_caption_items']
        self.assertIn('PDF original', item['note'])
        report=item['cut_list_unpositioned']
        self.assertEqual(report['rows'],[])
        self.assertIsNone(report['aprox_linhas_para_revisar'])
        self.assertIsNone(item['draft'])
        self.assertFalse(report['technical_export_allowed'])

    def test_too_small_table_gets_a_request_for_the_full_reference(self):
        image=Image.new("RGB",(360,440),"white")
        with patch.object(Path,'is_file',return_value=True), \
             patch.object(stock,'_words',side_effect=AssertionError("don't OCR below threshold")):
            self.assertEqual(stock.entries(image,Path('.')),[])
            [item]=stock.entries(image,Path('.'),report_unreadable=True)
        self.assertTrue(item['diagnostic'])
        self.assertIn('PDF original',item['note'])
        self.assertFalse(item['cut_list_unpositioned']['technical_export_allowed'])

    def test_letters_with_a_labeled_column_and_english_title(self):
        # Letters O and I need not exist and should never be interpolated.
        rows=[(tag,"Board","2","Oak",'3/4" x 4" x 8" (a)' if tag=="J" else '3/4" x 4" x 8"')
              for tag in "ABCDEFHJK"]
        words=fixture(rows)+[_word(.005,.042,"Bench")]
        for i in range(len(rows)):
            words.append(_word(.005,.123+.037*i,"B"))  # exploded-view callout outside table
        data=stock.compare_letters(words,words)
        self.assertEqual([q['code'] for q in data['rows']],list("ABCDEFHJK"))
        self.assertTrue(data['rotulos_por_letra'])
        self.assertEqual(data['rows'][-2]['footnote'],'A')
        self.assertEqual(data['rows'][-2]['twl_mm'],[19.05,101.6,203.2])
        self.assertFalse(data['technical_export_allowed'])

    def test_single_letter_I_and_O_abstain_even_when_OCR_agrees(self):
        rows=[(tag,"Board","2","Oak",'3/4" x 4" x 8"') for tag in "ABCDEFGHIJLMNOP"]
        word_fixture=fixture(rows)
        report=stock.compare_letters(word_fixture,word_fixture)
        self.assertIsNotNone(report)
        self.assertEqual([e['code'] for e in report['rows']],list("ABCDEFGHJLMNP"))

    def test_letter_rows_refuse_mixed_duplicate_or_reordered_labels(self):
        seq=lambda ids:[(c,"Board","2","Oak",'3/4" x 4" x 8"') for c in ids]
        good=fixture(seq("ABCDEF"))
        for ids in (['A','B','C','C','D','E','F'], ['A','C','B','D','E','F'],
                    ['A','B','C','D','E','F','G1'], ['Q','T','V','X','Z']):
            with self.subTest(ids=ids):
                self.assertIsNone(stock.compare_letters(good,fixture(seq(ids))))
        repeated=good+[(_word(x,.49,v)) for x,v in zip((.05,.18,.41,.50,.69),("PART","NAME","QTY","MATERIAL","THXWXL"))]
        self.assertIsNone(stock.compare_letters(repeated,repeated))

    def test_single_letter_table_disagreement_does_not_turn_into_a_guess(self):
        a=[(c,"Board","2","Oak",'3/4" x 4" x 8"') for c in "ABCDEFG"]
        b=a[:]
        b[0]=('A',"Board","2","Oak",'3/4 x 4" x 8"')
        b[3]=('D',"Board","2","Oak",'3/4" x 4" x 9"')
        data=stock.compare_letters(fixture(a),fixture(b))
        self.assertEqual([p['code'] for p in data['rows']],list("BCEFG"))
        self.assertFalse(data['technical_export_allowed'])
        for modified in (fixture(a)[2:], fixture(a,labels=("PART","NAME","QTY","MATERIAL","W X T X L"))):
            self.assertIsNone(stock.compare_letters(modified,modified))

    def test_letter_crop_proposal_needs_matching_headings_and_is_not_evidence(self):
        rows=[(c,"Board","2","Oak",'3/4" x 4" x 8"') for c in "ABCDEFG"]
        # A damaged Part label can propose where to look but cannot certify
        # the row: re-reading must recover the entire printed heading.
        blurred=fixture(rows,labels=("art","NAME","QTY","MATERIAL","TH X W X L"))
        self.assertIsNone(stock.compare_letters(blurred,blurred))
        rect=stock._table_crop_hint(blurred)
        self.assertIsNotNone(rect)
        self.assertLess(rect[0],.05)
        self.assertIsNone(stock._table_crop_hint(blurred[2:]))
        second=fixture(rows,labels=("art","NAME","QTY","MATERIAL","W X T X L"))
        self.assertIsNone(stock._table_crop_hint(second))

    def test_colour_panel_can_select_an_area_but_never_proves_its_content(self):
        from PIL import ImageDraw
        image=Image.new("RGB",(920,1200),"white")
        ImageDraw.Draw(image).rectangle((430,450,845,1040),fill=(222,175,128))
        region=stock.tinted_table_hint(image)
        self.assertIsNotNone(region)
        self.assertIsNone(stock.tinted_table_hint(Image.new("RGB",image.size,"white")))
        with patch.object(Path,'is_file',return_value=True), \
             patch.object(stock,'_words',side_effect=[[],[]]) as read:
            self.assertFalse(stock.entries(image,Path('.'),panel=region,panel_only=True))
        self.assertEqual(read.call_count,2)

    def test_original_pixels_only_if_pdf_page_is_just_one_unmodified_image(self):
        body=BytesIO()
        Image.new("RGB",(720,900),"white").save(body,format="PNG")
        raw=body.getvalue()
        with fitz.open() as doc:
            p=doc.new_page(width=540,height=675)
            p.insert_image(p.rect,stream=raw)
            self.assertEqual(stock.original_single_image(p).size,(720,900))
            p.draw_line((15,15),(100,100))
            self.assertIsNone(stock.original_single_image(p))
            q=doc.new_page(width=540,height=675)
            q.insert_image(fitz.Rect(60,60,400,450),stream=raw)
            self.assertIsNone(stock.original_single_image(q))

    def test_import_with_a_list_among_extra_views_never_assembles_or_blends(self):
        img=Image.new("RGB",(920,1200),"white")
        title='CUTTING LIST\nPART NAME QTY MATERIAL THXWXL'
        with patch('vision.offline_ocr',side_effect=['Front elevation','Section DD',title]),\
             patch.object(stock,'_words',side_effect=[fixture(ROWS),fixture(ROWS)]),\
             patch.object(Path,'is_file',return_value=True),\
             patch('vision._chat',side_effect=AssertionError('no AI')):
            result=vision.analyze(img,'','',extra_views=[(img,''),(img,'')])
        self.assertFalse(result['pieces'])
        [item]=result['pdf_caption_items']
        self.assertTrue(item['raster_stock_review'])
        self.assertIn('referência 3',item['label'])
        self.assertIn('desníveis',item['note'])
        self.assertIsNone(item['draft'])
        self.assertFalse(item['cut_list_unpositioned']['technical_export_allowed'])

    @unittest.skipUnless(os.name=='nt',"Tk window test on Windows CI")
    def test_windows_inventory_reports_stocks_and_refuses_export(self):
        from app import App
        a=App()
        self.addCleanup(a.destroy)
        im=Image.new("RGB",(920,1200),"white")
        with patch('vision.offline_ocr',return_value='CUTTING LIST\nPART NAME QTY MATERIAL THXWXL'),\
             patch.object(stock,'_words',side_effect=[fixture(ROWS),fixture(ROWS)]),\
             patch.object(Path,'is_file',return_value=True),patch('vision._chat',side_effect=AssertionError('no AI')):
            r=vision.analyze(im,'','')
        a.ai_result(r,a.analysis_revision,{})
        self.assertIn('M1',a.notes.get('1.0','end'))
        self.assertIn('Só estoque'.casefold(),a.status.get().casefold())
        self.assertFalse(a.parts)
        a.confirm.set(True)
        with patch('app.filedialog.askdirectory') as chooser,patch('app.messagebox.showerror') as erro:
            a.export()
        chooser.assert_not_called()
        self.assertIn('Gere um modelo',erro.call_args.args[1])


    @unittest.skipUnless(os.name=='nt',"Tk window test on Windows CI")
    def test_windows_letter_stock_for_review_cannot_export(self):
        from app import App
        a=App()
        self.addCleanup(a.destroy)
        image=Image.new("RGB",(920,1200),"white")
        rows=[(tag,"Board","2","Oak",'3/4" x 4" x 8"') for tag in "ABCDEF"]
        heading='BENCH CUTTING LIST PART NAME QTY MATERIAL TH X W X L A 3/4" x 4" x 8"'
        with patch('vision.offline_ocr',return_value=heading), \
             patch.object(stock,'_words',side_effect=[fixture(rows),fixture(rows)]), \
             patch.object(Path,'is_file',return_value=True), \
             patch('vision._chat',side_effect=AssertionError('no AI')):
            result=vision.analyze(image,'','')
        a.ai_result(result,a.analysis_revision,{})
        self.assertIn('A · Board',a.notes.get('1.0','end'))
        self.assertFalse(a.parts)
        a.confirm.set(True)
        with patch('app.filedialog.askdirectory') as chooser,patch('app.messagebox.showerror') as erro:
            a.export()
        chooser.assert_not_called()
        self.assertIn('Gere um modelo',erro.call_args.args[1])

    @unittest.skipUnless(os.name=='nt',"Tk window test on Windows CI")
    def test_windows_unreadable_inventory_remains_nonexportable(self):
        from app import App
        a=App()
        self.addCleanup(a.destroy)
        result=vision.pdf_caption_items.choose([stock.unreadable_entry()])
        a.ai_result(result,a.analysis_revision,{})
        self.assertIn('PDF original',a.notes.get('1.0','end'))
        self.assertIn('ilegíveis',a.status.get())
        self.assertFalse(a.parts)
        a.confirm.set(True)
        with patch('app.filedialog.askdirectory') as chooser,patch('app.messagebox.showerror') as erro:
            a.export()
        chooser.assert_not_called()
        self.assertIn('Gere um modelo',erro.call_args.args[1])


@unittest.skipUnless(os.getenv("FORMA3D_QA_IMPERIAL_RASTER") and os.getenv("FORMA3D_QA_IMPERIAL_RASTER_ORACLE"),
                         "requires separate public image and visually transcribed rows")
class PublicRasterStock(unittest.TestCase):
    def test_raster_source_rows_are_never_substituted_by_math(self):
        p=Path(os.environ['FORMA3D_QA_IMPERIAL_RASTER'])
        im,txt,_=vision.load_reference(p)
        with patch('vision._chat',side_effect=AssertionError('native OCR should suffice')):
            r=vision.analyze(im,txt,'')
        self.assertEqual(r['pieces'],[])
        [item]=r['pdf_caption_items']
        report=item['cut_list_unpositioned']
        oracle={}
        for line in Path(os.environ['FORMA3D_QA_IMPERIAL_RASTER_ORACLE']).read_text().splitlines():
            code,qty,*measurements=line.split()
            oracle[code]=[int(qty),*[float(sum(map(Fraction,v.split('-')))*Fraction(127,5)) for v in measurements]]
        self.assertEqual(len(oracle),34)
        got={d['code']:[d['quantity'],*d['twl_mm']] for d in report['rows']}
        for k,v in got.items():self.assertEqual(v,oracle[k],k)
        self.assertLess(len(got),len(oracle))
        self.assertEqual(got['D7'],[12,12.7,177.8,488.95])
        self.assertEqual(got['D11'],[12,6.35,492.125,619.125])
        self.assertIsNone(item['draft'])
        with tempfile.TemporaryDirectory() as folder:
            f=Path(folder)/'estoque-raster.pdf'
            with fitz.open() as doc,Image.open(p) as source:
                page=doc.new_page(width=source.width,height=source.height)
                page.insert_image(page.rect,filename=str(p))
                doc.save(f)
            pic,txt,_=vision.load_reference(f)
            self.assertIn('forma3d_raster_stock_original',pic.info)
            with patch('vision._chat',side_effect=AssertionError('image-only PDF should remain local')):
                pdf=vision.analyze(pic,txt,'')
            [note]=pdf['pdf_caption_items']
            self.assertEqual(note['cut_list_unpositioned'],report)
            self.assertEqual(pdf['pieces'],[])
