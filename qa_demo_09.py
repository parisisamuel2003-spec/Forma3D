"""Offline, fictitious presentation kit. Debug and test only."""
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch
import json
import sys
import fitz
from app import App
from test_focused_live_references import SynchronousWorker
from test_drawer_details import LEGEND, ORIGIN, FRONT, CUT
from test_drawer_view_links import TAG, EXPECTED

root=Path(sys.argv[1]).resolve()
root.mkdir(parents=True,exist_ok=True)
out=root/'Modelos de reserva'
out.mkdir(exist_ok=True)
demo=root/'01 - Catalogo de demonstracao.pdf'
front=root/'02 - Frente cotada.pdf'
cut=root/'03 - Corte lateral cotado.pdf'

def sketch(page,style):
    col=(0.06,.34,.43)
    if style=='front':
        page.draw_rect((97,134,391,320),color=col,width=2)
        page.draw_rect((105,250,232,309),color=col,fill=(.86,.93,.94))
        page.draw_rect((254,236,372,302),color=col,fill=(.83,.9,.94))
        page.draw_rect((239,145,245,310),color=col,fill=(.93,.81,.58))
    elif style=='cut':
        page.draw_rect((110,134,387,320),color=col,width=2)
        page.draw_rect((118,147,360,310),color=col,fill=(.93,.81,.58))
        page.draw_rect((111,237,122,307),color=col,fill=(.83,.9,.94))
    else:
        page.draw_rect((62,54,260,147),color=col,width=1.7)
        page.draw_rect((75,93,147,135),color=col,fill=(.86,.93,.94))
        page.draw_rect((169,87,244,133),color=col,fill=(.86,.93,.94))
        page.draw_rect((62,370,281,477),color=col,width=1.7)
        page.draw_rect((76,383,267,417),color=col,fill=(.86,.93,.94))
        page.draw_rect((76,431,267,465),color=col,fill=(.86,.93,.94))

for path,style,lines in ((front,'front',(TAG,ORIGIN,*FRONT)),(cut,'cut',(TAG,ORIGIN,*CUT))):
    with fitz.open() as doc:
        page=doc.new_page(width=690,height=750)
        sketch(page,style)
        page.insert_text((40,430),'\n'.join(lines),fontsize=13)
        doc.save(path)
with fitz.open() as doc:
    page=doc.new_page(width=690,height=750)
    sketch(page,'catalog')
    page.insert_text((40,180),LEGEND+'\n'+TAG)
    page.insert_text((40,510),'Gaveteiro: 1110 x 690 x 510 mm (LAP) com 4 gavetas\nReferência do móvel: GD-571')
    doc.save(demo)

ui=App()
try:
    ui.withdraw()
    with patch('app.filedialog.askopenfilename',return_value=str(demo)),patch('app.threading.Thread',SynchronousWorker),patch('vision._chat',side_effect=AssertionError('IA inesperada')),patch('app.messagebox.showerror') as err:
        ui.select()
        ui.update()
        err.assert_not_called()
    menu=next(x for x in ui.questions_panel.winfo_children() if isinstance(x,ttk.Combobox))
    assert len(menu['values'])==2
    menu.current(0)
    menu.event_generate('<<ComboboxSelected>>')
    ui.update()
    attach=next(x for x in ui.questions_panel.winfo_children() if isinstance(x,ttk.Button) and 'Adicionar vistas' in x.cget('text'))
    button=next(x for x in ui.details_actions.winfo_children() if isinstance(x,ttk.Button))
    assert 'volume' in button.cget('text')
    with patch('app.filedialog.askopenfilenames',return_value=(str(front),str(cut))):
        attach.invoke()
    assert [part.size for part in ui.parts]==EXPECTED
    assert 'Salvar peças para revisão' in button.cget('text')
    with patch('app.messagebox.askyesno',return_value=True),patch('app.filedialog.askdirectory',return_value=str(out)),patch('app.messagebox.showinfo'):
        button.invoke()
    paths=list(out.glob('*.skp'))
    assert len(paths)==1,paths
    print(json.dumps({'components':len(ui.parts),'backup':str(paths[0]),'sizes':EXPECTED}))
finally:
    ui.destroy()
