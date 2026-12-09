"""Optional Windows fidelity QA for the original public AZ-2020 manual."""
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch
import os
import sys

import fitz
from app import App
from reference_skp import reference_box
from test_focused_live_references import SynchronousWorker
from visual_panel_table import extract
from vision import unique_parts_table_page

source, out = map(Path,sys.argv[1:])
tess=Path(os.environ['FORMA3D_TESSDATA'])
expected=[
 ('702012',1,(600,350,15)),('312012',1,(379,350,15)),('302012',1,(379,350,15)),
 ('102012',1,(600,350,15)),('432012',2,(590,200,3)),('321009',3,(600,350,15)),
 ('82012',2,(562,185,15)),('371007',1,(298,75,15)),('421010',2,(520,306,3)),
 ('411010',2,(542,75,15)),('302013',4,(1842,65,25)),('611005',2,(224,64,15)),
]
with fitz.open(source) as pdf:
    assert [i+1 for i,p in enumerate(pdf) if extract(p,tess)]==[5]
    page=pdf[4]
    got=extract(page,tess)
    assert [(v['code'],v['quantity'],v['dims_mm']) for v in got]==expected
    page.set_rotation(90)
    assert not extract(page,tess)
    page.set_rotation(0)
    # Remove the length from just one data row. Never silently drop it or
    # substitute the dimension from a nearby row.
    page.add_redact_annot(fitz.Rect(382,246,405,262),fill=None)
    page.apply_redactions(graphics=0)
    assert not extract(page,tess)

assert unique_parts_table_page(source)==5
assert not list(out.glob('*.skp'))
ui=App();ui.withdraw()
try:
    with patch('app.filedialog.askopenfilename',return_value=str(source)), \
         patch('app.threading.Thread',SynchronousWorker), \
         patch('app.needs_setup',return_value=True), \
         patch('vision._chat',side_effect=AssertionError('no remote AI')), \
         patch('app.messagebox.showerror') as err,patch('app.messagebox.showinfo'):
        ui.select();ui.update()
        assert ui.page.get()=='5'
        menu=next(w for w in ui.questions_panel.winfo_children() if isinstance(w,ttk.Combobox))
        assert len(menu['values'])==12
        export=next(w for w in ui.details_actions.winfo_children() if isinstance(w,ttk.Button))
        for i,(code,qty,dims) in enumerate(expected):
            menu.current(i);menu.event_generate('<<ComboboxSelected>>');ui.update()
            note=ui.notes.get('1.0','end')
            assert code in menu.get() and f'Quantidade na lista: {qty}' in note
            assert 'vista explodida' in note and ui.ref.find_withtag('cota_foco')
            assert reference_box(ui.visual_draft)==('chapa',dims)
            if code in ('82012','421010'):
                ui.export()
                err.assert_called_once();err.reset_mock()
                with patch('app.messagebox.askyesno',return_value=True),patch('app.filedialog.askdirectory',return_value=str(out)):
                    export.invoke()
        err.assert_not_called()
    assert len(list(out.glob('*.skp')))==2
    print('Twelve row references match the public original; two distinct drawer blanks exported only for review')
finally:
    ui.destroy()

