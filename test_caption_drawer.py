import unittest
from unittest.mock import MagicMock, patch

from app import App
from caption_drawer import preview
from engine import parse_geometry
import test_pdf_caption_items
from vision import analyze


WIDE = '01 Gaveteiro: 1,68 m x 0,72 m x 0,57 m (LAP) com estrutura interna em MDF, 9 gavetas'
NARROW = '01 Gaveteiro: 970 x 490 x 820 mm (LPA) com 4 gavetas e 6 rodízios'


class CabinetCaptionTests(unittest.TestCase):
    load = test_pdf_caption_items.SeparatePdfCaptions.load

    def test_two_similar_titles_keep_distinct_exterior_and_counts(self):
        for position in ((320,300),(40,500)):
            with self.subTest(position=position):
                picture, text = self.load(WIDE.replace(" com estrutura", "\ncom estrutura"),
                                          NARROW.replace(" com 4", "\ncom 4"),pos=position)
                with patch('vision._chat',side_effect=AssertionError), patch('vision.cached_reference_ocr',side_effect=AssertionError):
                    r = analyze(picture,text,'')
                items = r['pdf_caption_items']
                self.assertEqual(len(items),2)
                self.assertEqual(r['pieces'],[])
                for entry,expected,qty in zip(items,[(1680,570,720),(970,490,820)],[9,4]):
                    self.assertIn(f'{qty} gavetas',entry['label'])
                    self.assertEqual(entry['draft']['kind'],'partial')
                    _,parts,qs,_=parse_geometry(entry['draft']['model'])
                    self.assertEqual([p.size for p in parts],[expected])
                    self.assertFalse(qs)
                    self.assertIn('divisões',entry['note'])
                    self.assertNotIn('6 gavetas',entry['label'])

    def test_no_wrong_order_implicit_units_or_conflicting_internal_dims(self):
        for bad in (
            WIDE.replace('(LAP)',''),
            WIDE.replace('(LAP)','(LAA)'),
            WIDE.replace('0,57 m','0,57'),
            WIDE.replace('1,68','-1,68'),
            WIDE + '\nAltura interna 60 cm',
            WIDE + '\n550 x 410 mm',
            WIDE.replace('Gaveteiro', 'Gaveteiro curvo'),
        ):
            with self.subTest(text=bad):
                self.assertIsNone(preview(bad))
        self.assertIsNone(preview(WIDE,{'altura_mm':880}))
        self.assertIsNone(preview(WIDE,conflicts={'profundidade_mm'}))

    def test_uncertain_count_is_not_guessed(self):
        for raw in (WIDE.replace('9 gavetas','7 a 9 gavetas'),WIDE+' / variante de 3 gavetas',
                    WIDE.replace('9 gavetas','com rodízios')):
            r,_=preview(raw)
            self.assertNotIn('gavetas',r['caption_detail']['label'])
            self.assertEqual(r['visual_draft']['model']['pieces'][0]['size_mm'],[1680,570,720])

    def test_standalone_drawer_requests_its_own_views_and_blocks_export(self):
        pic, text = self.load(WIDE)
        with patch('vision._chat',side_effect=AssertionError),patch('vision.cached_reference_ocr',side_effect=AssertionError):
            r=analyze(pic,text,'')
        fake=MagicMock(analysis_revision=1,ai_session={})
        with patch('app.ttk.Button') as action,patch('app.ttk.Label'):
            App.ai_result(fake,r,1,{})
        self.assertIn('gaveteiro',action.call_args_list[0].kwargs['text'])
        self.assertNotIn('gancho',str(fake.note.call_args))
        fake.show_cabinet.assert_not_called()
        fake.busy=False
        fake.visual_draft=r['visual_draft']
        with patch('app.filedialog.askdirectory') as dialog:
            App.export(fake)
        self.assertIn('parcial',str(fake.error.call_args))
        dialog.assert_not_called()
