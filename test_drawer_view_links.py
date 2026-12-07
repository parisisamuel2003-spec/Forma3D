import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import fitz
from app import App, caption_route
from test_drawer_details import LEGEND, ORIGIN, FRONT, CUT
from test_focused_live_references import SynchronousWorker
from vision import load_reference, analyze


TAG = 'Referência do móvel: GD-417'
EXPECTED = [(410,18,185),(380,21,215),(19,420,535)]


def make_pdf(path, lines):
    with fitz.open() as doc:
        page=doc.new_page(width=690,height=750)
        page.insert_text((40,300),'\n'.join(lines))
        doc.save(path)
    return path


class LinkedDrawers(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.main=make_pdf(self.folder/'legenda.pdf',(LEGEND,TAG))
        self.front=make_pdf(self.folder/'frente.pdf',(TAG,ORIGIN,*FRONT))
        self.cut=make_pdf(self.folder/'corte.pdf',(TAG,ORIGIN,*CUT))

    def review(self, files):
        im,txt,_=load_reference(self.main)
        extras=[load_reference(f)[:2] for f in files]
        self.assertTrue(caption_route(im,extra=extras))
        with patch('vision._chat',side_effect=AssertionError),patch('vision.cached_reference_ocr',side_effect=AssertionError):
            return analyze(im,txt,'',extra_views=extras)

    def test_accepts_three_matching_pdfs_in_either_view_order(self):
        for paths in ((self.front,self.cut),(self.cut,self.front)):
            with self.subTest(paths=paths):
                r=self.review(paths)
                self.assertTrue(r['caption_verified_views'])
                self.assertEqual([tuple(p['size_mm']) for p in r['visual_draft']['model']['pieces']],EXPECTED)
                self.assertEqual(r['visual_draft']['kind'],'partial')
                self.assertFalse(r['pieces'])

    def test_preserves_preview_for_wrong_id_origin_or_missing_view(self):
        wrong=make_pdf(self.folder/'wrong.pdf',(TAG.replace('417','354'),ORIGIN,*CUT))
        origin=make_pdf(self.folder/'origin.pdf',(TAG,'Origem: topo direito',*CUT))
        unlabelled=make_pdf(self.folder/'unlabelled.pdf',(ORIGIN,*CUT))
        for paths,explain in (((self.front,wrong),'mesma referência'),
                              ((self.front,origin),'origem'),
                              ((self.front,unlabelled),'mesma referência'),
                              ((self.front,),'corte lateral')):
            with self.subTest(explain=explain):
                r=self.review(paths)
                self.assertNotIn('caption_verified_views',r)
                self.assertIn(explain,r['questions'][0])
                self.assertEqual(r['visual_draft']['model']['overall_mm'],[930,480,610])
                self.assertFalse(r['pieces'])

    def test_conflicting_duplicate_never_overwrites_previously_measured_parts(self):
        self.main=make_pdf(self.folder/'completa.pdf',(LEGEND,TAG,ORIGIN,*FRONT,*CUT))
        altered=make_pdf(self.folder/'alterado.pdf',(TAG,ORIGIN,*CUT[:-1],CUT[-1].replace('18','20')))
        r=self.review((altered,))
        self.assertIn('versões diferentes',r['questions'][0])
        self.assertEqual([tuple(p['size_mm']) for p in r['visual_draft']['model']['pieces']],EXPECTED)

    @unittest.skipUnless(sys.platform=='win32','Teste Tk no Windows')
    def test_app_add_views_works_without_model_setup_and_keeps_export_blocked(self):
        app=App()
        self.addCleanup(app.destroy)
        with patch('app.filedialog.askopenfilename',return_value=str(self.main)), \
             patch('app.filedialog.askopenfilenames',return_value=(str(self.front),str(self.cut))), \
             patch('app.threading.Thread',SynchronousWorker), \
             patch('app.needs_setup',side_effect=AssertionError('unexpected setup')), \
             patch('vision._chat',side_effect=AssertionError), \
             patch('app.messagebox.showerror') as err:
            app.select(); app.update()
            self.assertEqual(len(app.parts),1)
            app.preview_btn.invoke(); app.update()
            err.assert_not_called()
            self.assertEqual([p.size for p in app.parts],EXPECTED)
            self.assertEqual(app.visual_draft['kind'],'partial')
            with patch('app.filedialog.askdirectory',side_effect=AssertionError('export blocked')):
                app.export()
            self.assertIn('parcial',str(err.call_args))
