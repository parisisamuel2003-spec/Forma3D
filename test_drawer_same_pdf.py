import sys, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import ttk
from unittest.mock import patch
import fitz
from openskp import SkpFile
from app import App
from test_drawer_view_links import TAG, EXPECTED
from test_drawer_details import LEGEND, ORIGIN, FRONT, CUT
from test_focused_live_references import SynchronousWorker
from vision import load_reference, analyze


class DrawerSamePdf(unittest.TestCase):
    def setUp(self):
        temporary=TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder=Path(temporary.name)

    def pdf(self, *after, rotate=()):
        path=self.folder/'gaveteiro.pdf'
        with fitz.open() as doc:
            for i,rows in enumerate([(LEGEND,TAG),*after]):
                page=doc.new_page()
                page.insert_text((40,180),'\n'.join(rows))
                if i in rotate:
                    page.set_rotation(90)
            doc.save(path)
        return path

    def read(self, path):
        im,txt,_=load_reference(path)
        with patch('vision._chat',side_effect=AssertionError('no AI')):
            return analyze(im,txt,'')

    def test_find_same_id_views_out_of_order(self):
        r=self.read(self.pdf((TAG,ORIGIN,*CUT),(TAG,ORIGIN,*FRONT)))
        item,=r['pdf_caption_items']
        self.assertTrue(item['auto_details']['caption_verified_views'])
        self.assertEqual([tuple(p['size_mm']) for p in item['auto_details']['visual_draft']['model']['pieces']],EXPECTED)
        self.assertEqual(r['pieces'],[])

    def test_missing_conflicting_or_duplicate_caption_stay_at_outer_volume(self):
        front=(TAG,ORIGIN,*FRONT)
        cut=(TAG,ORIGIN,*CUT)
        for rows in [(front,), (front,(TAG.replace('417','571'),ORIGIN,*CUT)),
                     (front,cut,(TAG,ORIGIN,*CUT[:-1],CUT[-1].replace('18','20'))),
                     (front,cut,(LEGEND,TAG))]:
            with self.subTest(rows=rows):
                r=self.read(self.pdf(*rows))
                self.assertNotIn('pdf_caption_items',r)
                self.assertNotIn('caption_verified_views',r)
                self.assertEqual(r['visual_draft']['model']['overall_mm'],[930,480,610])

    def test_rotated_and_colliding_details_are_not_assembled(self):
        front=(TAG,ORIGIN,*FRONT)
        cut=(TAG,ORIGIN,*CUT)
        collision=(TAG,ORIGIN,*FRONT[:2],FRONT[2].replace('X=500','X=26'),FRONT[3])
        for path in [
            lambda:self.pdf(front,cut,rotate=(2,)),
            lambda:self.pdf(collision,cut),
        ]:
            r=self.read(path())
            self.assertNotIn('pdf_caption_items',r)
            self.assertEqual(r['visual_draft']['model']['overall_mm'],[930,480,610])

    @unittest.skipUnless(sys.platform=='win32','Tk no Windows')
    def test_ui_one_file_exports_three_editable_review_pieces(self):
        p=self.pdf((TAG,ORIGIN,*FRONT),(TAG,ORIGIN,*CUT))
        app=App()
        self.addCleanup(app.destroy)
        app.withdraw()
        with patch('app.filedialog.askopenfilename',return_value=str(p)), \
             patch('app.filedialog.askdirectory',return_value=str(self.folder)), \
             patch('app.threading.Thread',SynchronousWorker), \
             patch('app.needs_setup',side_effect=AssertionError('no setup')), \
             patch('vision._chat',side_effect=AssertionError('no AI')), \
             patch('app.messagebox.askyesno',return_value=True),patch('app.messagebox.showinfo'), \
             patch('app.messagebox.showerror') as err:
            app.select();app.update()
            self.assertEqual([p.size for p in app.parts],EXPECTED)
            app.export()
            err.assert_called_once()
            err.reset_mock()
            next(x for x in app.details_actions.winfo_children() if isinstance(x,ttk.Button)).invoke()
            err.assert_not_called()
            skp,=self.folder.glob('*.skp')
            document=SkpFile.open(skp).parse()
            self.assertEqual(len(document.root.instances),3)
            self.assertEqual(len(document.definitions),3)
            self.assertTrue(all('NAO FABRICAR' in d.name for d in document.definitions.values()))

