"""End-to-end Windows UI QA against a new public manual; no live AI."""
import sys
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch
import fitz
import coded_panel_table as table
from app import App
from test_focused_live_references import SynchronousWorker
from reference_skp import reference_box
from vision import unique_parts_table_page

p,out=map(Path,sys.argv[1:])
# Transcribed from the manufacturer's printed table, not parser output.
expected=[(1972,450,12,1),(720,450,12,1),(720,450,12,1),(2000,452,15,1),
 (708,450,12,2),(1115,260,12,2),(1972,260,12,1),(550,260,12,2),(1103,260,12,2),
 (550,64,15,2),(848,260,12,3),(260,145,12,2),(550,50,12,2),(848,64,12,2),
 (502,96,12,2),(400,96,12,4),(502,96,12,2),(562,178,15,2),(376,96,12,2),(520,400,2.5,2),
 (520,562,15,2),(733,425,15,1),(860,360,15,1),(1992,360,2.5,2),(1992,430,2.5,1),
 (1992,338,2.5,2),(550,300,12,2),(848,300,12,1),(550,64,12,2),(520,562,15,2),(733,425,15,1)]
with fitz.open(p) as doc:
    assert [bool(table.inspect(p,p.get_text())) for p in doc]==[False,True,False,False]
    page=doc[1]
    report=table.inspect(page,page.get_text())
    assert not table.entries(report) and not table.entries(report,'cm')
    assert not table.inspect(page,page.get_text()+'\nMedidas em cm.')
    assert [(*dims,qty) for _,_,dims,qty,_,_ in report['rows']]==expected
    # Removing one dimension must reject the complete schedule, not silently drop a row.
    page.add_redact_annot(fitz.Rect(300,100.4,334,112.3),fill=None)
    page.apply_redactions(graphics=0)
    assert table.inspect(page,page.get_text()) is None
assert unique_parts_table_page(p)==2
assert not list(out.glob('*.skp'))
ui=App();ui.withdraw()
def widget(parent,kind):
    return next(x for x in parent.winfo_children() if isinstance(x,kind))
try:
    with patch('app.filedialog.askopenfilename',return_value=str(p)),patch('app.threading.Thread',SynchronousWorker),patch('app.needs_setup',return_value=True),patch('vision._chat',side_effect=AssertionError('no AI')),patch('app.messagebox.showinfo'),patch('app.messagebox.showerror') as err:
        ui.select();ui.update()
        assert ui.page.get()=='2' and not ui.parts
        assert 'Nenhuma chapa' in ui.notes.get('1.0','end'), (ui.status.get(),ui.notes.get('1.0','end'))
        ask=widget(ui.details_actions,ttk.Button)
        with patch('app.messagebox.askyesno',return_value=False):
            ask.invoke();ui.update()
        assert not ui.parts and not list(out.glob('*.skp'))
        with patch('app.messagebox.askyesno',return_value=True):
            ask.invoke();ui.update()
            menu=widget(ui.questions_panel,ttk.Combobox)
            assert len(menu['values'])==31
            for i,dims in enumerate(expected):
                menu.current(i);menu.event_generate('<<ComboboxSelected>>');ui.update()
                assert ui.ref.find_withtag('cota_foco')
                assert reference_box(ui.visual_draft)==('chapa',dims[:3])
                assert ('Quantidade na lista: '+str(dims[3])) in ui.notes.get('1.0','end')
                if i in (0,19,30):
                    ui.export()
                    err.assert_called_once()
                    err.reset_mock()
                    with patch('app.filedialog.askdirectory',return_value=str(out)):
                        widget(ui.details_actions,ttk.Button).invoke()
            err.assert_not_called()
    assert len(list(out.glob('*.skp')))==3
    print('31 rows match printed dimensions and quantities; unit gate and 3 review exports passed')
finally:
    ui.destroy()

