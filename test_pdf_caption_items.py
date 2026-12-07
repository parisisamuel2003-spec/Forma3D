from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import MagicMock, patch

import fitz

from app import App
from vision import analyze, load_reference


FIRST = 'Painel com 5 ganchos\n154 x 92 cm (LA)\nMDF de 21 mm'
SECOND = 'Painel com 3 ganchos\n1120 x 720 mm (LA)\nMDF de 16 mm'
OTHER = 'Gaveteiro com 6 gavetas\n960 x 450 x 690 mm (LPA)\nMDF de 18 mm'


class SeparatePdfCaptions(TestCase):
    def load(self, left, right=None, *, pos=(320,300), rotate=0):
        with TemporaryDirectory() as root:
            path = Path(root) / 'folha.pdf'
            with fitz.open() as doc:
                page = doc.new_page(width=660, height=720)
                page.insert_text((40,300), left)
                if right is not None:
                    page.insert_text(pos, right)
                page.set_rotation(rotate)
                doc.save(path)
            return load_reference(path)[:2]

    def read(self, pic, text):
        with patch('vision.cached_reference_ocr', side_effect=AssertionError('called OCR')), \
             patch('vision._chat', side_effect=AssertionError('called Qwen')):
            return analyze(pic, text, '')

    def test_two_panels_keep_their_dimensions_side_by_side_and_stacked(self):
        for pos in ((320,300), (40,470)):
            with self.subTest(position=pos):
                im, txt = self.load(FIRST, SECOND, pos=pos)
                result = self.read(im, txt)
                self.assertFalse(result['pieces'])
                items = result['pdf_caption_items']
                self.assertEqual(len(items), 2)
                self.assertEqual([entry['draft']['model']['overall_mm'] for entry in items],
                                 [[1540,21,920],[1120,16,720]])
                self.assertTrue(all(entry['draft']['kind']=='partial' for entry in items))
                dimension = 0 if pos[0] > 40 else 1
                self.assertLess(items[0]['focus'][dimension+2], items[1]['focus'][dimension])

    def test_cabinet_dimensions_do_not_leak_into_panel_and_vice_versa(self):
        im, txt = self.load(FIRST, OTHER)
        items = self.read(im, txt)['pdf_caption_items']
        self.assertEqual([i['label'] for i in items], ['Painel com 5 ganchos','Gaveteiro com 6 gavetas'])
        self.assertEqual(items[0]['draft']['model']['overall_mm'], [1540,21,920])
        self.assertIsNone(items[1]['draft'])

    def test_missing_thickness_does_not_borrow_from_neighbour(self):
        im, txt = self.load(FIRST.split('\nMDF')[0], OTHER)
        self.assertTrue(all(item['draft'] is None for item in self.read(im, txt)['pdf_caption_items']))

    def test_two_headings_in_same_block_are_listed_without_any_geometry(self):
        im, txt = self.load(FIRST+'\n'+SECOND)
        items = self.read(im, txt)['pdf_caption_items']
        self.assertEqual(len(items), 2)
        self.assertTrue(all(item['draft'] is None for item in items))

    def test_rotated_coordinates_not_used(self):
        im, _ = self.load(FIRST, OTHER, rotate=90)
        self.assertNotIn('forma3d_catalog_items', im.info)

    def test_ui_selects_one_item_and_clears_stale_geometry_for_other(self):
        im, txt = self.load(FIRST, OTHER)
        result = self.read(im, txt)
        app = MagicMock(analysis_revision=5, busy=False)
        with patch('app.ttk.Label'), patch('app.ttk.Combobox') as factory:
            App.show_pdf_caption_items(app, result['pdf_caption_items'], 5)
        menu = factory.return_value
        select = menu.bind.call_args.args[1]
        menu.current.return_value = 0
        select(None)
        app.show_visual_draft.assert_called_once_with(result['pdf_caption_items'][0]['draft'], 5)
        menu.current.return_value = 1
        select(None)
        self.assertEqual(app.clear_model.call_count, 2)
        self.assertEqual(app.reference_focus.call_args.args[0], result['pdf_caption_items'][1]['focus'])

    def test_proven_native_caption_can_autostart_without_ollama_setup(self):
        im, txt = self.load(FIRST)
        app = MagicMock(im=im, extra_views=[])
        app.auto_generate.get.return_value = True
        with patch('app.filedialog.askopenfilename', return_value='folha.pdf'), \
             patch('app.needs_setup', side_effect=AssertionError('must not check prerequisites')):
            app.busy = False
            app.reference_options.winfo_manager.return_value = ''
            app.manual_panel.winfo_manager.return_value = ''
            app.user_dimensions = {}
            App.select(app)
        app.run_ai.assert_called_once()
