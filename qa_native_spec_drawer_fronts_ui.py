"""Public original CIN23019, negative controls, and Windows UI export QA."""
from pathlib import Path
import sys
from tkinter import ttk
from unittest.mock import patch

import fitz
from app import App
from reference_skp import reference_box
import native_spec_drawer_fronts as reader
from test_focused_live_references import SynchronousWorker
from vision import unique_parts_table_page,load_reference,analyze

source,negative,other,out=map(Path,sys.argv[1:])
assert unique_parts_table_page(source)==2
assert not list(out.glob('*.skp'))
expected=[((480,20,125),2),((480,20,320),1)]
with fitz.open(source) as doc:
    assert [i+1 for i,p in enumerate(doc) if reader.extract(p)]==[2]
    page=doc[4]
    xref,=page.get_contents()
    raw=doc.xref_stream(xref)
    prior=rb'FRENTE GAVETAS) Tj' + b'\n0.017 -1.225 Td\n' + rb'[(2 )0.5(PE\307AS)] TJ'
    assert raw.count(prior)==1
    doc.update_stream(xref,raw.replace(prior,prior.replace(b'[(2 )',b'[(3 )')))
    assert not reader.extract(doc[1])
with fitz.open(other) as doc:
    assert not any(reader.extract(p) for p in doc)
with patch('vision._chat',side_effect=AssertionError('no AI')):
    for f in sorted(negative.glob('cin-fault-*.pdf')):
        assert unique_parts_table_page(f) is None,f
        im,txt,_=load_reference(f,1)
        result=analyze(im,txt,'')
        refs=result.get('pdf_caption_items',[])
        assert len(refs)==1 and refs[0]['diagnostic'] and not refs[0]['draft'],f
    im,txt,_=load_reference(other,0)
    refs=analyze(im,txt,'')['pdf_caption_items']
    assert all(x['diagnostic'] and not x['draft'] for x in refs)
ui=App();ui.withdraw()
def widget(parent,kind):
    return next(x for x in parent.winfo_children() if isinstance(x,kind))
try:
    with patch('app.filedialog.askopenfilename',return_value=str(source)), \
         patch('app.threading.Thread',SynchronousWorker), \
         patch('app.needs_setup',return_value=True), \
         patch('vision._chat',side_effect=AssertionError('no AI')), \
         patch('app.messagebox.showinfo'),patch('app.messagebox.showerror') as err:
        ui.select();ui.update()
        assert ui.page.get()=='2'
        menu=widget(ui.questions_panel,ttk.Combobox)
        export=widget(ui.details_actions,ttk.Button)
        assert len(menu['values'])==2
        for i,(dims,qty) in enumerate(expected):
            menu.current(i);menu.event_generate('<<ComboboxSelected>>');ui.update()
            assert ui.ref.find_withtag('cota_foco')
            assert reference_box(ui.visual_draft)==('chapa',dims)
            assert f'Quantidade no documento: {qty}.' in ui.notes.get('1.0','end')
            ui.export()
            err.assert_called_once();err.reset_mock()
            with patch('app.filedialog.askdirectory',return_value=str(out)),patch('app.messagebox.askyesno',return_value=True):
                export.invoke()
            err.assert_not_called()
        assert len(list(out.glob('*.skp')))==2
        with patch('app.filedialog.askopenfilename',return_value=str(negative/'cin-fault-height-front-view.pdf')):
            ui.auto_generate.set(False)
            ui.select();ui.page.set('2');ui.refresh_reference()
            ui.run_ai();ui.update()
            menu=widget(ui.questions_panel,ttk.Combobox)
            assert len(menu['values'])==1
            menu.current(0);menu.event_generate('<<ComboboxSelected>>');ui.update()
            assert not ui.parts and widget(ui.details_actions,ttk.Button).instate(['disabled'])
            assert 'Nenhum SKP foi liberado' in ui.notes.get('1.0','end')
            ui.export()
            err.assert_called_once()
    print('Original CIN23019: 2 review files, quantities checked, direct export blocked. Eleven mutated PDFs and quantity-control denied.')
finally:
    ui.destroy()

