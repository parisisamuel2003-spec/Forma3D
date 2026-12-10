"""UI handoff requires confirmation before any stock list becomes geometry."""
from pathlib import Path
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch

import fitz
from openskp import SkpFile

import app
import vision
from imperial_material_list import entries
from test_imperial_material_list import table
from underlaid_drawer_review import draft_from_stock


DRAWER=[
    ('1 Drawer Faces (1)','3/4" x 7" x 23"'),
    ('2 Drawer Fronts and Backs (2)','1/2" x 6" x 20 1/2"'),
    ('3 Drawer Sides (2)','1/2" x 6" x 15"'),
    ('4 Drawer Bottoms (1)','1/4" x 15" x 21"'),
    ('5 Drawer Slides (1)','16" reference'),
]


class RabbetedInventory(unittest.TestCase):
    def test_missing_and_ambiguous_roles_cannot_enable_confirmation_path(self):
        cases=((DRAWER[:2]+[('3 Drawer Sides (3)',DRAWER[2][1])]+DRAWER[3:],False),
               (DRAWER+[('6 Drawer Face (1)',DRAWER[0][1])],False),
               (DRAWER,True))
        for rows,enabled in cases:
            with self.subTest(rows=rows),fitz.open() as doc:
                table(doc.new_page(),"Drawer",rows,column_gap=165)
                e,=entries(doc)
                self.assertEqual("rabbet_drawer_stock" in e,enabled)
                self.assertIsNone(e["draft"])
                self.assertIs(e["cut_list_unpositioned"]["technical_export_allowed"],False)
                if enabled:
                    stock=e["rabbet_drawer_stock"]
                    with self.assertRaises(ValueError): draft_from_stock(stock,"6,35")
                    with self.assertRaises(ValueError): draft_from_stock(stock,"5",topology_confirmed=True)
                    self.assertEqual(len(draft_from_stock(stock,"6,35",topology_confirmed=True)["model"]["pieces"]),5)
                    self.assertEqual(len(draft_from_stock(stock,"6,35","5",topology_confirmed=True)["model"]["pieces"]),6)

    def test_application_entry_point_lists_then_saves_review_only_after_confirming(self):
        try:
            w=app.App()
        except tk.TclError as exc:
            if "display" not in str(exc).lower(): raise
            self.skipTest("requires platform Tk display")
        self.addCleanup(w.destroy)
        def walk(widget):
            for child in widget.winfo_children():
                yield child
                yield from walk(child)
        def widget(label):
            return next(c for c in walk(w) if isinstance(c,app.ttk.Button) and c.cget("text")==label)
        with tempfile.TemporaryDirectory() as root, fitz.open() as doc:
            table(doc.new_page(),"Drawer",DRAWER,column_gap=165)
            reference=Path(root)/'drawer.pdf'
            doc.save(reference)
            img,txt,_=vision.load_reference(reference)
            with patch('vision._chat',side_effect=AssertionError('No Qwen call')), +                 patch('vision._light_panel_read',side_effect=AssertionError('No Qwen light call')):
                data=vision.analyze(img,txt,'')
            w.show_pdf_caption_items(data['pdf_caption_items'],w.analysis_revision)
            self.assertEqual(w.parts,[])
            switch=widget('Conferir caixa com rebaixos')
            with patch('app.ask_rabbeted_drawer',return_value=None):
                switch.invoke()
            self.assertEqual(w.parts,[])
            with patch('app.ask_rabbeted_drawer',return_value=('6,35','5')):
                switch.invoke()
            self.assertEqual(len(w.parts),6)
            self.assertEqual(sum(p.shape=='profile' for p in w.parts),2)
            self.assertFalse(w.confirm.get())
            with patch('app.filedialog.askdirectory',return_value=root) as folder, +                    patch('app.messagebox.askyesno',return_value=True), +                    patch('app.messagebox.showinfo'),patch('app.messagebox.showerror') as error:
                w.format.set('STL')
                w.export()
                folder.assert_not_called()
                error.assert_called_once()
                w.format.set('SKP moderno')
                widget('Exportar prévia da gaveta').invoke()
                folder.assert_called_once()
            f,=Path(root).glob('Forma3D_PREVIA*.skp')
            parsed=SkpFile.open(str(f)).parse()
            self.assertEqual(len({i.ref_idx for i in parsed.root.instances}),6)
