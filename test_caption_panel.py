from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import os
import sys
from unittest.mock import patch

import fitz
from PIL import Image

from caption_panel import QUESTION, preview
from engine import parse_geometry
from vision import analyze, load_reference

TITLE = 'Painel com 7 ganchos'
CAPTION = f'{TITLE}\nDimensões: 1,35 x 0,82 m (LA)\nChapa de MDF de 19 mm'


class CaptionPanelTest(unittest.TestCase):
    def test_dimension_formats_and_xyz_order(self):
        for pair in ('1,35 × 0,82 m (LA)', '135 cm x 820 mm (L x A)',
                     '1350 x 820 mm (L A)', '135 x\n82 cm (LA)'):
            with self.subTest(pair=pair):
                result, axes = preview(f'{TITLE}\n{pair}\nMDF 1,9 cm')
                self.assertEqual(axes, dict(largura_mm=1350, altura_mm=820, profundidade_mm=19))
                self.assertEqual(result['questions'], [QUESTION])
                self.assertEqual(result['pieces'], [])
                self.assertEqual(parse_geometry(result)[1], [])
                draft = result['visual_draft']
                self.assertEqual(draft['kind'], 'partial')
                _, parts, _, _ = parse_geometry(draft['model'])
                self.assertEqual(len(parts), 1)
                self.assertEqual(parts[0].size, (1350, 19, 820))
                self.assertNotIn('gancho', parts[0].name.casefold())

    def test_ambiguous_or_complex_captions_decline(self):
        for text in (
            CAPTION.replace('(LA)', '(AL)'),
            CAPTION.replace(' m (LA)', ' (LA)'),
            CAPTION.replace('1,35 x 0,82 m', '135 cm x 82'),
            CAPTION.replace('0,82 m (LA)', '0,82 x 0,60 m (LA)'),
            CAPTION.replace('MDF de 19 mm', 'MDF'),
            CAPTION.replace('MDF de 19 mm', 'ganchos de 19 mm em MDF'),
            CAPTION.replace('MDF de 19 mm', 'MDF 190 mm'),
            CAPTION.replace('Painel com', 'Painel curvo com'),
            CAPTION.replace('1,35', '-1,35'),
            CAPTION + '\nEspessura: 32 mm',
            CAPTION + '\n120 x 45 cm (LA)',
            CAPTION + '\nPainel com 4 ganchos',
            CAPTION + '\nEstante',
        ):
            with self.subTest(text=text):
                self.assertIsNone(preview(text))
        self.assertIsNone(preview(CAPTION, {'largura_mm': 1300}))
        self.assertIsNone(preview(CAPTION, conflicts={'altura_mm'}))

    def test_imported_pdf_produces_one_partial_piece_without_ocr_or_vision(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'legenda.pdf'
            with fitz.open() as doc:
                page = doc.new_page()
                page.draw_rect((90, 90, 400, 290))
                for i in range(7):
                    page.draw_circle((110+i*43, 150), 3)
                page.insert_text((90, 330), CAPTION)
                doc.save(path)
            picture, text, pages = load_reference(path)
            self.assertEqual(pages, 1)
            self.assertIn('Posições de cotas', text)
            self.assertTrue(picture.info['forma3d_caption_ready'])
            progress = []
            session = {}
            with patch('vision._chat', side_effect=AssertionError('Qwen must not run')), \
                 patch('vision.cached_reference_ocr', side_effect=AssertionError('OCR must not run')):
                result = analyze(picture, text, '', session=session, progress=progress.append)
            self.assertEqual(result['questions'], [QUESTION])
            self.assertTrue(result['caption_refinement'])
            self.assertEqual(session['dimension_evidence']['altura_mm'], 820)
            self.assertIn('legenda', progress[-1])

    def test_uncertified_or_truncated_text_and_extra_views_do_not_shortcut(self):
        pic = Image.new('RGB', (50, 50), 'white')
        for full, extra in ((False, []), (True, [(pic.copy(), '')])):
            pic.info['forma3d_caption_ready'] = preview(CAPTION) if full else None
            with patch('vision.cached_reference_ocr', return_value=''), \
                 patch('vision.read_view', side_effect=RuntimeError('roteia para a análise normal')) as evidence:
                with self.assertRaisesRegex(ValueError if extra else RuntimeError, 'interpretar as vistas' if extra else 'análise normal'):
                    analyze(pic, CAPTION, '', extra_views=extra)
            self.assertTrue(evidence.called)

    def test_partial_draft_refuses_export_before_opening_dialog(self):
        from app import App
        from types import SimpleNamespace
        result, _ = preview(CAPTION)
        fake = SimpleNamespace(busy=False, visual_draft=result['visual_draft'],
                               error=lambda message: message)
        with patch('app.filedialog.askdirectory', side_effect=AssertionError('export blocked')):
            self.assertIn('parcial', App.export(fake))

    def test_result_offers_coted_details_and_reference_but_not_a_form(self):
        from app import App
        from unittest.mock import MagicMock
        result, _ = preview(CAPTION)
        app = MagicMock(analysis_revision=1, ai_session={})
        with patch('app.ttk.Button') as button, patch('app.ttk.Label'):
            App.ai_result(app, result, 1, {})
        app.show_visual_draft.assert_called_once_with(result['visual_draft'], 1)
        app.show_questions.assert_not_called()
        app.show_cabinet.assert_not_called()
        self.assertEqual(button.call_args_list[0].kwargs['command'], app.add_requested_views)
        self.assertIn('ganchos', button.call_args_list[0].kwargs['text'])
        app.note.assert_called_once()
        self.assertIn(QUESTION, app.note.call_args.args[0])

    @unittest.skipUnless(sys.platform == 'win32' or os.environ.get('DISPLAY'), 'Requer tela Tk')
    def test_app_import_shows_only_the_missing_detail_action(self):
        from app import App
        from test_focused_live_references import SynchronousWorker
        app = App()
        self.addCleanup(app.destroy)
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'painel-ficticio.pdf'
            with fitz.open() as doc:
                page=doc.new_page()
                page.insert_text((60,300),CAPTION)
                doc.save(path)
            with patch('app.filedialog.askopenfilename', return_value=str(path)), \
                 patch('app.threading.Thread', SynchronousWorker), \
                 patch('app.needs_setup', return_value=False), \
                 patch('vision._chat', side_effect=AssertionError('Qwen must not run')), \
                 patch('app.messagebox.showerror') as error:
                app.select()
                app.update()
                error.assert_not_called()
            self.assertEqual(app.visual_draft['kind'], 'partial')
            self.assertEqual(len(app.parts), 1)
            self.assertEqual(app.parts[0].size, (1350, 19, 820))
            self.assertEqual(app.preview_btn.cget('text'), 'Adicionar vista cotada dos ganchos')
            self.assertFalse(app.answers)
            self.assertFalse(app.cabinet_inputs)
            with patch('app.messagebox.showerror') as rejected, \
                 patch('app.filedialog.askdirectory') as dialog:
                app.export_button.invoke()
                self.assertIn('parcial', str(rejected.call_args))
                dialog.assert_not_called()


if __name__ == '__main__':
    unittest.main()
