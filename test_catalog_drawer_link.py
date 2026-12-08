from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import ttk
from unittest import TestCase,skipUnless
from unittest.mock import patch
import sys
import fitz
from PIL import ImageTk
from openskp import SkpFile
from app import App
from vision import analyze,load_reference
from test_drawer_view_links import make_pdf,TAG
from test_drawer_details import LEGEND,ORIGIN,FRONT,CUT

def catalog(path, duplicate=False):
    with fitz.open() as doc:
        page=doc.new_page(width=690,height=750)
        page.insert_text((40,180),LEGEND+'\n'+TAG)
        other=('Gaveteiro: 1110 x 690 x 510 mm (LAP) com 4 gavetas\n'+
                (TAG if duplicate else 'Referência do móvel: GD-571'))
        page.insert_text((40,510),other)
        doc.save(path)
    return path

@skipUnless(sys.platform=='win32','Teste Tk no Windows')
class CatalogDrawerLink(TestCase):
 def test_ui_link_parts_isolated_and_review_only(self):
    with TemporaryDirectory() as root:
        d=Path(root)
        im,t,_=load_reference(catalog(d/'principal.pdf'))
        items=analyze(im,t,'')['pdf_caption_items']
        self.assertEqual(len(items),2)
        self.assertTrue(all(x.get('linked_caption') for x in items))
        front=make_pdf(d/'frente.pdf',(TAG,ORIGIN,*FRONT))
        cut=make_pdf(d/'corte.pdf',(TAG,ORIGIN,*CUT))
        wrong=make_pdf(d/'wrong.pdf',(TAG.replace('417','571'),ORIGIN,*CUT))
        app=App()
        try:
            app.withdraw(); app.im=im
            app.thumb=ImageTk.PhotoImage(im.copy().resize((300,100)))
            app.show_pdf_caption_items(items,app.analysis_revision)
            menu=next(x for x in app.questions_panel.winfo_children() if isinstance(x,ttk.Combobox))
            attach=next(x for x in app.questions_panel.winfo_children() if isinstance(x,ttk.Button)
                       and 'Adicionar vistas' in x.cget('text'))
            export=next(x for x in app.details_actions.winfo_children() if isinstance(x,ttk.Button))
            def select(i):
                menu.current(i);menu.event_generate('<<ComboboxSelected>>');app.update()
            def add(*paths):
                with patch('app.filedialog.askopenfilenames',return_value=tuple(map(str,paths))):
                    attach.invoke()
            select(0)
            add(front,wrong)
            self.assertEqual(len(app.parts),1)
            self.assertIn('não combinadas',app.notes.get('1.0','end'))
            add(front)
            self.assertEqual(len(app.parts),1)
            self.assertIn('corte lateral',app.notes.get('1.0','end'))
            self.assertIn('Vista guardada',app.notes.get('1.0','end'))
            add(front)
            self.assertEqual(len(app.parts),1)
            add(wrong)
            self.assertIn('não combinadas',app.notes.get('1.0','end'))
            select(1)
            add(cut)
            self.assertEqual(app.parts[0].size,(1110,510,690))
            select(0)
            add(cut)
            self.assertEqual([p.size for p in app.parts],[(410,18,185),(380,21,215),(19,420,535)])
            add(front)
            self.assertEqual(len(app.parts),3)
            self.assertIn('prévia anterior',app.notes.get('1.0','end'))
            with patch.object(app,'error') as err:
                app.export()
                err.assert_called_once()
            with patch('app.messagebox.askyesno',return_value=True),patch('app.filedialog.askdirectory',return_value=root),patch('app.messagebox.showinfo'):
                export.invoke()
            path=d/'Forma3D_REVISAO_NAO_FABRICAR_gd-417.skp'
            result=SkpFile.open(path).parse()
            self.assertEqual(len(result.root.instances),3)
            self.assertTrue(all('NAO FABRICAR' in part.name for part in result.definitions.values()))
            select(1)
            self.assertEqual(app.parts[0].size,(1110,510,690))
            add(front,cut)
            self.assertEqual(len(app.parts),1)
            select(0)
            self.assertEqual(len(app.parts),3)
        finally:
            app.destroy()

 def test_duplicate_id_on_page_does_not_bind_details(self):
    with TemporaryDirectory() as root:
        im,t,_=load_reference(catalog(Path(root)/'principal.pdf',True))
        items=analyze(im,t,'')['pdf_caption_items']
        self.assertEqual(len(items),2)
        self.assertTrue(all(x.get('linked_caption') is None for x in items))
        self.assertTrue(all(x.get('draft') for x in items))

