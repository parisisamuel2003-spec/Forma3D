"""Optional Windows QA with the public CLDF GAV original; widths are fictitious."""
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch
import sys

from app import App
from test_focused_live_references import SynchronousWorker
from reference_skp import reference_box

p,out=map(Path,sys.argv[1:])
ui=App()
ui.withdraw()
def button(parent, text):
    return next(w for w in parent.winfo_children()
                if isinstance(w,ttk.Button) and text in w.cget('text'))
try:
    with patch('app.filedialog.askopenfilename',return_value=str(p)), \
         patch('app.threading.Thread',SynchronousWorker), \
         patch('app.needs_setup',return_value=True), \
         patch('vision._chat',side_effect=AssertionError('no AI')), \
         patch('app.messagebox.showerror') as err, patch('app.messagebox.showinfo'):
        ui.auto_generate.set(False)
        ui.select()
        ui.page.set('3')
        ui.refresh_reference()
        ui.run_ai()
        ui.update()
        assert ui.page.get()=='3' and not ui.parts
        menu=next(w for w in ui.questions_panel.winfo_children() if isinstance(w,ttk.Combobox))
        assert len(menu['values'])==3
        width_btn=button(ui.questions_panel,'Informar largura da frente')
        export=next(w for w in ui.details_actions.winfo_children() if isinstance(w,ttk.Button))
        for i,width in enumerate((390,395,400)):
            menu.current(i);menu.event_generate('<<ComboboxSelected>>');ui.update()
            assert not ui.parts and export.instate(['disabled']) and ui.ref.find_withtag('cota_foco')
            assert 'Altura 153 mm' in ui.notes.get('1.0','end')
            with patch('app.simpledialog.askstring',return_value=None):
                width_btn.invoke()
            assert not ui.parts and export.instate(['disabled'])
            with patch('app.simpledialog.askstring',return_value='0'):
                width_btn.invoke()
            err.assert_called_once()
            err.reset_mock()
            assert not ui.parts and export.instate(['disabled'])
            with patch('app.simpledialog.askstring',return_value=str(width)):
                width_btn.invoke()
            assert not export.instate(['disabled']) and reference_box(ui.visual_draft)==('chapa',(width,25,153))
            assert 'Largura informada por voc'+chr(234) in ui.notes.get('1.0','end')
            ui.export()
            err.assert_called_once()
            err.reset_mock()
            with patch('app.messagebox.askyesno',return_value=True),patch('app.filedialog.askdirectory',return_value=str(out)):
                export.invoke()
            err.assert_not_called()
        assert len(list(out.glob('*.skp')))==3
        print('Three individual review exports; no width assumption; fabrication blocked')
finally:
    ui.destroy()

