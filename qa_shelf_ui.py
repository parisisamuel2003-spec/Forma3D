import sys
from tkinter import ttk
from pathlib import Path
from unittest.mock import patch
from app import App
from test_focused_live_references import SynchronousWorker
from reference_skp import reference_box

ref,out=map(Path,sys.argv[1:])
u=App();u.withdraw()
def find(container,typ,predicate=lambda w:True):
    return next(x for x in container.winfo_children() if isinstance(x,typ) and predicate(x))
try:
    with patch('app.filedialog.askopenfilename',return_value=str(ref)),patch('app.threading.Thread',SynchronousWorker),patch('app.needs_setup',return_value=True),patch('vision._chat',side_effect=AssertionError('no AI')),patch('app.messagebox.showerror') as err,patch('app.messagebox.askyesno',return_value=True) as confirm,patch('app.messagebox.showinfo'):
        u.select();u.update()
        picker=find(u.questions_panel,ttk.Combobox)
        picker.set('m');find(u.details_actions,ttk.Button).invoke();u.update()
        menu=find(u.questions_panel,ttk.Combobox)
        assert len(menu['values'])>=2
        menu.current(1);menu.event_generate('<<ComboboxSelected>>');u.update()
        export=find(u.details_actions,ttk.Button)
        assert not u.parts and export.instate(['disabled'])
        assert '380 mm' in u.notes.get('1.0','end')
        assert u.ref.find_withtag('cota_foco')
        width=find(u.questions_panel,ttk.Button,lambda w:'Informar largura' in w.cget('text'))
        with patch('app.simpledialog.askstring',side_effect=['', '800 mm','744 mm']):
            width.invoke()
            assert export.instate(['disabled'])
            width.invoke()
            assert export.instate(['disabled'])
            assert err.call_count==2
            err.reset_mock()
            width.invoke();u.update()
        assert [tuple(p.size) for p in u.parts]==[(744,410,18)]
        assert reference_box(u.visual_draft)==('chapa',(744,410,18))
        assert '380 mm' in u.notes.get('1.0','end')
        assert u.parts[0].xyz==(0,0,0)
        u.export()
        err.assert_called_once()
        err.reset_mock()
        with patch('app.filedialog.askdirectory',return_value=str(out)):
            export.invoke()
        err.assert_not_called()
        assert 'não serve para fabricação' in confirm.call_args.args[1].lower()
        assert len(list(out.glob('*.skp')))==1
        print('UI: shelf detail selected, invalid width rejected and valid test width required; isolated board only')
finally:
    u.destroy()
