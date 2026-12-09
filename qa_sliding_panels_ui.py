"""Optional UI QA against the original public CLDF file (page 1)."""
import sys
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch
from app import App
from test_focused_live_references import SynchronousWorker
from reference_skp import reference_box

p,out=map(Path,sys.argv[1:])
ui=App();ui.withdraw()
def widget(parent,kind):
    return next(x for x in parent.winfo_children() if isinstance(x,kind))
try:
    with patch('app.filedialog.askopenfilename',return_value=str(p)),patch('app.threading.Thread',SynchronousWorker),patch('app.needs_setup',return_value=True),patch('vision._chat',side_effect=AssertionError('no AI')),patch('app.messagebox.showinfo'),patch('app.messagebox.askyesno',return_value=True),patch('app.messagebox.showerror') as err:
        ui.select();ui.update()
        assert not ui.parts
        widget(ui.questions_panel,ttk.Combobox).set('m')
        widget(ui.details_actions,ttk.Button).invoke();ui.update()
        menu=widget(ui.questions_panel,ttk.Combobox)
        door_id=[i for i,v in enumerate(menu['values']) if 'Porta de correr' in v]
        assert len(door_id)==2
        for i in door_id:
            menu.current(i);menu.event_generate('<<ComboboxSelected>>');ui.update()
            assert ui.ref.find_withtag('cota_foco')
            assert [tuple(p.size) for p in ui.parts]==[(400,18,637)]
            assert reference_box(ui.visual_draft)==('chapa',(400,18,637))
            assert 'Sem posição nos trilhos' in ui.notes.get('1.0','end')
            ui.export()
            err.assert_called_once()
            err.reset_mock()
            with patch('app.filedialog.askdirectory',return_value=str(out)):
                widget(ui.details_actions,ttk.Button).invoke()
        err.assert_not_called()
        assert len(list(out.glob('*.skp')))==2
        print('UI: two distinct review panels; no technical export or track inference')
finally:
    ui.destroy()
