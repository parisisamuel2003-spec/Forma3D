from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from tkinter import ttk
from PIL import ImageTk
import fitz

from app import App
from reference_skp import reference_box
from vision import load_reference,analyze

class CatalogScopeUI(TestCase):
 def test_shelf_is_blocked_until_order_and_scope_are_both_confirmed(self):
    with TemporaryDirectory() as root:
        target=Path(root)/'ficha.pdf'
        with fitz.open() as doc:
            page=doc.new_page()
            page.insert_text((40,120),'Estantes: 1,42m x 1,95m x 0,43m com MDF branco 25mm')
            doc.save(target)
        im,txt,_=load_reference(target)
        with patch('vision._chat',side_effect=AssertionError('Qwen inesperado')):
            items=analyze(im,txt,'')['pdf_caption_items']
        app=App()
        try:
            app.withdraw()
            app.im=im
            app.thumb=ImageTk.PhotoImage(im.copy().resize((300,100)))
            app.show_pdf_caption_items(items,app.analysis_revision)
            menu=next(x for x in app.questions_panel.winfo_children() if isinstance(x,ttk.Combobox))
            confirm=next(x for x in app.questions_panel.winfo_children() if isinstance(x,ttk.Button))
            button=next(x for x in app.details_actions.winfo_children() if isinstance(x,ttk.Button))
            menu.current(0); menu.event_generate('<<ComboboxSelected>>'); app.update()
            self.assertTrue(button.instate(['disabled']))
            review=next(x for x in app.questions_panel.winfo_children() if isinstance(x,ttk.Button)
                        and 'Revisar' in x.cget('text'))
            with patch('app.messagebox.showinfo') as dialog:
                review.invoke()
                self.assertIn('ordem das três cotas',dialog.call_args.args[1])
                self.assertIn('uma unidade ou do conjunto',dialog.call_args.args[1])
            with patch('app.simpledialog.askstring',return_value='lap'),patch('app.messagebox.askyesnocancel',return_value=None):
                confirm.invoke()
            self.assertTrue(button.instate(['disabled']))
            with patch('app.simpledialog.askstring',return_value='lap'),patch('app.messagebox.askyesnocancel',return_value=False):
                confirm.invoke()
            self.assertFalse(button.instate(['disabled']))
            self.assertEqual(reference_box(app.visual_draft),('estante',(1420,430,1950)))
            self.assertEqual(app.visual_draft['reference_scope'],'conjunto')
            with patch('app.messagebox.showinfo') as dialog:
                review.invoke()
                self.assertIn('P 430 mm (conjunto)',dialog.call_args.args[1])
                self.assertIn('alturas das prateleiras',dialog.call_args.args[1])
            with patch.object(app,'error') as error:
                app.export()
                error.assert_called_once()
            with patch('app.filedialog.askdirectory',return_value=root),patch('app.messagebox.showinfo'),patch('app.messagebox.askyesno',return_value=True):
                button.invoke()
            self.assertTrue((Path(root)/'Forma3D_REFERENCIA_NAO_FABRICAR_Estante_Conjunto.skp').is_file())
        finally:
            app.destroy()

