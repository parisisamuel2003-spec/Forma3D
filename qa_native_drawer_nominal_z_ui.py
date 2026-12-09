"""Windows UI and nominal-position negative controls for public CIN23019."""
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch
import sys

import fitz
from app import App
from reference_skp import reference_box
import native_spec_drawer_fronts as reader
from test_focused_live_references import SynchronousWorker
from vision import load_reference,analyze

source,controls,other,out=map(Path,sys.argv[1:])
z_expected=((335.,460.),(15.,))
axes=((480,20,125),(480,20,320))
with fitz.open(source) as doc:
    rows=reader.extract(doc[1])
    assert tuple(r['nominal_z_mm'] for r in rows)==z_expected
    assert all(r['body_height_mm']==620 for r in rows)
    page=doc[2]
    labels=[box for raw,box,(dx,_) in reader._figure_labels(page)
            if raw=='1,5' and abs(dx)<.03 and 270<box.y0<278 and 182<box.x0<188]
    assert len(labels)==1
    page.add_redact_annot(labels[0],fill=None)
    page.apply_redactions(graphics=0)
    failed=reader.extract(doc[1])
    assert len(failed)==2 and not any('nominal_z_mm' in r for r in failed)
with fitz.open(source) as doc:
    doc[2].set_rotation(90)
    assert not any('nominal_z_mm' in r for r in reader.extract(doc[1]))
with fitz.open(other) as doc:
    assert not any('nominal_z_mm' in r for p in doc for r in reader.extract(p))

with patch('vision._chat',side_effect=AssertionError('no AI')):
    for f in sorted(controls.glob('cin-z-fault-*.pdf')):
        im,t,_=load_reference(f,1)
        refs=analyze(im,t,'')['pdf_caption_items']
        if len(refs)==1 and f.name.endswith('ordem-invertida.pdf'):
            assert refs[0]['diagnostic'] and not refs[0]['draft']
            continue
        assert len(refs)==2,f
        notes=' '.join(x['note'] for x in refs)
        assert 'Cotas verticais nominais' not in notes and 'pela cadeia de cotas' in notes,(f,notes)
        assert tuple(reference_box(x['draft'])[1] for x in refs)==axes,f

ui=App();ui.withdraw()
def first(parent,kind):
    return next(x for x in parent.winfo_children() if isinstance(x,kind))
try:
    with patch('app.filedialog.askopenfilename',return_value=str(source)), \
         patch('app.threading.Thread',SynchronousWorker), \
         patch('app.needs_setup',return_value=True), \
         patch('vision._chat',side_effect=AssertionError('no AI')), \
         patch('app.messagebox.showinfo'),patch('app.messagebox.showerror') as err:
        ui.select();ui.update()
        assert ui.page.get()=='2'
        menu=first(ui.questions_panel,ttk.Combobox)
        save=first(ui.details_actions,ttk.Button)
        assert len(menu['values'])==2
        for i,ts in enumerate(('335 / 460','15')):
            menu.current(i);menu.event_generate('<<ComboboxSelected>>');ui.update()
            assert reference_box(ui.visual_draft)==('chapa',axes[i])
            assert len(ui.parts)==1 and ui.parts[0].xyz==(0,0,0)
            notes=ui.notes.get('1.0','end')
            assert f'face inferior: {ts} mm' in notes and 'sem os rod' in notes and 'X e Y' in notes
            ui.export()
            err.assert_called_once();err.reset_mock()
            with patch('app.filedialog.askdirectory',return_value=str(out)),patch('app.messagebox.askyesno',return_value=True):
                save.invoke()
            err.assert_not_called()
        assert len(list(out.glob('*.skp')))==2
    print('Nominal Z reviewed in two entries. Six mutated controls, missing lower label and rotation do not position parts.')
finally:
    ui.destroy()

