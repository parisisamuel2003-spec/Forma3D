import sys
from tkinter import ttk
from pathlib import Path
from unittest.mock import patch
from app import App
from test_focused_live_references import SynchronousWorker

ref,out=map(Path,sys.argv[1:])
u=App();u.withdraw()
def find(container,typ):
    return next(x for x in container.winfo_children() if isinstance(x,typ))
try:
    with patch('app.filedialog.askopenfilename',return_value=str(ref)),patch('app.threading.Thread',SynchronousWorker),patch('app.needs_setup',return_value=True),patch('vision._chat',side_effect=AssertionError('no AI')),patch('app.messagebox.showerror') as err,patch('app.messagebox.askyesno',return_value=True) as confirm,patch('app.messagebox.showinfo'):
        u.select();u.update()
        assert not u.parts and 'unidade' in u.status.get()
        picker=find(u.questions_panel,ttk.Combobox)
        b=find(u.details_actions,ttk.Button)
        picker.set('cm');b.invoke();u.update()
        err.assert_called_once()
        err.reset_mock()
        assert not u.parts
        picker.set('m');b.invoke();u.update()
        menu=find(u.questions_panel,ttk.Combobox)
        menu.current(0);menu.event_generate('<<ComboboxSelected>>');u.update()
        assert [tuple(p.size) for p in u.parts]==[(800,525,740)]
        u.export()
        err.assert_called_once()
        err.reset_mock()
        with patch('app.filedialog.askdirectory',return_value=str(out)):
            find(u.details_actions,ttk.Button).invoke()
        err.assert_not_called()
        assert 'não serve para fabricação' in confirm.call_args.args[1]
        assert len(list(out.glob('*.skp')))==1
        print('UI: unit confirmation, wrong unit rejected, overall volume only')
finally:
    u.destroy()
