"""Optional Dell test against the original publicly available CLDF sheet."""
import sys
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch
from app import App
from test_focused_live_references import SynchronousWorker

ref,out=map(Path,sys.argv[1:])
u=App();u.withdraw()
def find(panel, typ, label=None):
    return next(w for w in panel.winfo_children() if isinstance(w,typ) and (label is None or label in w.cget('text')))

try:
    with patch('app.filedialog.askopenfilename',return_value=str(ref)),patch('app.threading.Thread',SynchronousWorker),patch('app.needs_setup',return_value=True),patch('vision._chat',side_effect=AssertionError('no AI')),patch('app.messagebox.showerror') as err,patch('app.messagebox.askyesno',return_value=True) as confirm,patch('app.messagebox.showinfo'):
        u.select();u.update()
        pick=find(u.questions_panel,ttk.Combobox)
        pick.set('m');find(u.details_actions,ttk.Button).invoke();u.update()
        menu=find(u.questions_panel,ttk.Combobox)
        menu.current(1);menu.event_generate('<<ComboboxSelected>>');u.update()
        place=find(u.questions_panel,ttk.Button,'Informar pos')
        assert place.instate(['disabled'])
        width=find(u.questions_panel,ttk.Button,'Informar largura')
        with patch('app.simpledialog.askstring',return_value='744'):
            width.invoke()
        u.update()
        assert place.instate(['!disabled'])
        assert u.parts[0].xyz==(0,0,0)
        with patch('app.ask_shelf_offsets',side_effect=[('100','65'),('28','')]):
            place.invoke()
            place.invoke()
        assert err.call_count==2
        assert u.parts[0].xyz==(0,0,0)
        err.reset_mock()
        with patch('app.ask_shelf_offsets',return_value=('2,8 cm','65')):
            place.invoke();u.update()
        assert [tuple(p.size) for p in u.parts]==[(744,410,18)]
        assert [tuple(p.xyz) for p in u.parts]==[(28,65,380)]
        assert 'posicionada' in u.status.get().lower()
        assert 'informados por você' in u.notes.get('1.0','end')
        with patch('app.ask_shelf_offsets',return_value=('90','65')):
            place.invoke();u.update()
        err.assert_called_once()
        err.reset_mock()
        assert [tuple(p.xyz) for p in u.parts]==[(28,65,380)]
        u.export()
        err.assert_called_once()
        err.reset_mock()
        with patch('app.filedialog.askdirectory',return_value=str(out)):
            find(u.details_actions,ttk.Button,'Salvar prateleira posicionada').invoke()
        err.assert_not_called()
        assert 'não inclui o armário' in confirm.call_args.args[1].lower()
        assert len(list(out.glob('*.skp')))==1
        with patch('app.simpledialog.askstring',return_value='740'):
            width.invoke();u.update()
        assert u.parts[0].xyz==(0,0,0)
        assert 'posicionada' not in find(u.details_actions,ttk.Button).cget('text')
        print('UI: user inputs checked, origin saved, width edit invalidates the old position')
finally:
    u.destroy()
