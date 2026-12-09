"""Optional Windows QA for the original CREA-PR public page and altered in-memory controls."""
from pathlib import Path
import sys
from tkinter import ttk
from unittest.mock import patch

import fitz

from app import App
import native_drawer_height_chains as chains
from test_focused_live_references import SynchronousWorker
from vision import load_reference,analyze

source,negative=map(Path,sys.argv[1:])
expected=(('frente',('0,09','0,12','0,12','0,29')),('corte',('0,08','0,11','0,11','0,27')))

with fitz.open(source) as doc:
    page=doc[16]
    assert [(v['view'],v['printed']) for v in chains.extract(page)]==list(expected)
    page.set_rotation(90)
    assert not chains.extract(page)
    page.set_rotation(0)
    picks=[box for text,box,direction in chains._labels(page)
           if text=='0,09' and abs(direction[0])<.04 and 1286<box.x0<1300 and 1670<box.y0<1690]
    assert len(picks)==1
    page.add_redact_annot(picks[0],fill=None)
    page.apply_redactions(graphics=0)
    assert not chains.extract(page), 'one missing label must invalidate the paired diagnosis'
with fitz.open(source) as doc:
    page=doc[16]
    page.insert_text((1100,2020),'Gaveteiro - Frente')
    assert not chains.extract(page), 'duplicate caption cannot choose a view'
with fitz.open(negative) as doc:
    assert not chains.extract(doc[9])

with patch('vision._chat',side_effect=AssertionError('no AI')), \
     patch('vision.cached_reference_ocr',side_effect=AssertionError('no OCR')):
    im,text,_=load_reference(source,16)
    r=analyze(im,text,'')
    assert not r['pieces'] and not r['overall_mm']
    assert all(v['draft'] is None for v in r['pdf_caption_items'])

ui=App()
ui.withdraw()
try:
    with patch('app.filedialog.askopenfilename',return_value=str(source)), \
         patch('app.filedialog.askdirectory',side_effect=AssertionError('no file picker for diagnostics')), \
         patch('app.threading.Thread',SynchronousWorker), \
         patch('app.needs_setup',return_value=True), \
         patch('vision._chat',side_effect=AssertionError('no AI')), \
         patch('vision.cached_reference_ocr',side_effect=AssertionError('no OCR')), \
         patch('app.messagebox.showinfo') as info,patch('app.messagebox.showerror') as err:
        ui.auto_generate.set(False)
        ui.select()
        ui.page.set('17')
        ui.refresh_reference()
        ui.run_ai()
        ui.update()
        menu=next(w for w in ui.questions_panel.winfo_children() if isinstance(w,ttk.Combobox))
        save=next(w for w in ui.details_actions.winfo_children() if isinstance(w,ttk.Button))
        review=next(w for w in ui.questions_panel.winfo_children() if isinstance(w,ttk.Button)
                    and w.cget('text').startswith('Revisar'))
        assert len(menu['values'])==2
        for i,(key,values) in enumerate(expected):
            menu.current(i);menu.event_generate('<<ComboboxSelected>>');ui.update()
            note=ui.notes.get('1.0','end')
            other=expected[1-i][1]
            assert ' / '.join(values) in note and ' / '.join(other) not in note
            assert 'unidade' in note and not ui.parts and save.instate(['disabled'])
            assert ui.ref.find_withtag('cota_foco')
            review.invoke()
            info.assert_called_once()
            assert ' / '.join(values) in info.call_args.args[1]
            info.reset_mock()
            ui.export()
            err.assert_called_once()
            err.reset_mock()
    print('CREA p17: two separately highlighted native chains, export blocked; altered controls and Nonoai p10 abstain')
finally:
    ui.destroy()

