import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import threading, json, math, time, re
from pathlib import Path
from dataclasses import asdict
from PIL import ImageTk
from engine import Spec, TYPES, build, skp, dxf, stl, cutlist, parse_geometry, geometry_json
from vision import load_reference, analyze, unique_parts_table_page
from cabinet import FIELDS as CABINET_FIELDS, input_fields, collect_replies
from runtime import needs_setup
from light_panel_assist import FORM_LABELS as LIGHT_PANEL_LABELS
from drawing import shapes,fit,pdf
from visual_draft import provisional
from part_recovery import answer_updates
from round_table import MANUAL_FIELDS as TABLE_FIELDS, manual_round_table
from export_files import free_stem, write_new_file
from reference_skp import reference_box, write_reference_skp
from caption_modules import draft as catalog_volume
from drawer_view_links import combine as combine_drawer_views
from drawer_details import NEXT as DRAWER_DETAIL_NEXT
from catalog_review import page_summary, review_text, write_linked_review
from door_interference import door_interference_message


def caption_route(image, *, edited=False, extra=()):
    info=getattr(image,'info',None)
    if not isinstance(info,dict): return False
    ready=info.get('forma3d_caption_ready')
    return bool((info.get('forma3d_outline_anchors') and not edited and not extra) or
                info.get('forma3d_catalog_items') or
               info.get('forma3d_coded_table') or info.get('forma3d_projection_schedule') or
                (ready and not edited and (not extra or ready[0].get('caption_link'))) or
                (info.get('forma3d_drawer_views_present') and not edited and not extra))



def ask_shelf_offsets(parent, initial=('', '')):
    class Offsets(simpledialog.Dialog):
        def body(self, panel):
            boxes=[]
            for i,label in enumerate(('Da lateral esquerda externa até a prateleira (mm)',
                                       'Da frente externa até a frente da prateleira (mm)')):
                ttk.Label(panel,text=label,wraplength=270).grid(row=i,column=0,sticky='w',padx=5,pady=5)
                field=ttk.Entry(panel,width=11)
                field.insert(0,initial[i])
                field.grid(row=i,column=1,padx=5)
                boxes.append(field)
            self.fields=boxes
            return boxes[0]

        def apply(self):
            self.result=tuple(field.get().strip() for field in self.fields)

    return Offsets(parent,title='Posicionar prateleira em planta').result


def ask_rabbeted_drawer(parent,detail=None):
    class Drawer(simpledialog.Dialog):
        def body(self,panel):
            self.depth=tk.StringVar(value=f"{detail['depth_mm']:.6f}".rstrip('0').rstrip('.').replace('.',',') if detail else '')
            self.overhang=tk.StringVar()
            self.confirmed=tk.BooleanVar()
            ttk.Label(panel,wraplength=435,justify='left',text=(
                'Use só se as duas laterais têm rebaixos internos passantes, iguais nos dois topos. '
                'Cada rebaixo recebe toda a espessura da frente ou traseira. O fundo fica por baixo, '
                'rente às quatro bordas da caixa.')).pack(anchor='w',pady=(4,6))
            ttk.Checkbutton(panel,text='Confirmei esse encaixe e esse fundo no desenho',variable=self.confirmed).pack(anchor='w')
            ttk.Label(panel,text='Profundidade do rebaixo na espessura da lateral (mm)').pack(anchor='w',pady=(8,2))
            if detail:
                ttk.Label(panel,text=f"Do detalhe cotado da lateral, pág. {detail['page']}. Confira no PDF.",
                          wraplength=435).pack(anchor='w')
            start=ttk.Entry(panel,textvariable=self.depth)
            start.pack(anchor='w')
            ttk.Label(panel,wraplength=435,justify='left',text=(
                'Se a frente decorativa estiver centralizada e encostada na caixa, informe quanto '
                'ela desce abaixo do fundo (mm). Deixe em branco para mostrar só a caixa.')).pack(anchor='w',pady=(8,2))
            ttk.Entry(panel,textvariable=self.overhang).pack(anchor='w')
            return start
        def validate(self):
            if self.confirmed.get() and self.depth.get().strip():
                return True
            messagebox.showerror('Conferir caixa','Confirme o encaixe e digite a profundidade cotada do rebaixo.',parent=self)
            return False
        def apply(self):
            self.result=(self.depth.get(),self.overhang.get().strip())
    return Drawer(parent,title='Caixa de gaveta com rebaixos').result


class ScrollFrame(ttk.Frame):
    """Bounded form area with focus-driven scrolling for keyboard users."""
    def __init__(self, parent, *, height):
        super().__init__(parent)
        self.canvas=tk.Canvas(self,height=height,background='#eef1f5',highlightthickness=0,takefocus=False)
        scrollbar=ttk.Scrollbar(self,orient='vertical',command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right',fill='y'); self.canvas.pack(side='left',fill='both',expand=True)
        self.body=ttk.Frame(self.canvas)
        self.window=self.canvas.create_window((0,0),window=self.body,anchor='nw')
        self.body.bind('<Configure>',lambda event:self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>',lambda event:self.canvas.itemconfigure(self.window,width=event.width))
        self.bind_wheel(self.canvas); self.bind_wheel(self.body)

    def bind_wheel(self,widget):
        widget.bind('<MouseWheel>',lambda e:self.canvas.yview_scroll(-1 if e.delta>0 else 1,'units'))
        widget.bind('<Button-4>',lambda e:self.canvas.yview_scroll(-1,'units'))
        widget.bind('<Button-5>',lambda e:self.canvas.yview_scroll(1,'units'))

    def reveal(self,widget):
        self.update_idletasks()
        total=self.body.winfo_height()
        y=widget.winfo_rooty()-self.body.winfo_rooty()
        start=self.canvas.canvasy(0); visible=self.canvas.winfo_height()
        if y < start: self.canvas.yview_moveto(max(0,y-4)/max(total,1))
        elif y+widget.winfo_height()>start+visible:
            self.canvas.yview_moveto(max(0,y+widget.winfo_height()-visible+4)/max(total,1))

class App(tk.Tk):
    def __init__(self):
        super().__init__(); self.title('Forma3D | Studio de mobiliário'); self.geometry(f'{max(920,min(1180,self.winfo_screenwidth()-32))}x{max(680,min(790,self.winfo_screenheight()-96))}'); self.minsize(920,680); self.configure(bg='#eef1f5'); self.path=None; self.im=None; self.parts=[]; self.spec=None; self.yaw=.65; self.pitch=.38; self.last=None; self.busy=False; self.reference_revision=0; self.analysis_revision=0
        st=ttk.Style(self); st.theme_use('clam'); st.configure('.',font=('Segoe UI',10)); st.configure('TFrame',background='#eef1f5'); st.configure('TLabel',background='#eef1f5',foreground='#223044'); st.configure('Title.TLabel',font=('Segoe UI',23,'bold')); st.configure('TButton',padding=5); st.configure('Accent.TButton',background='#234b72',foreground='white'); st.map('Accent.TButton',background=[('active','#35658e')]); st.configure('Section.TLabel',font=('Segoe UI',11,'bold')); st.configure('Status.TLabel',background='#dbe8f6',foreground='#173757')
        header=ttk.Frame(self,padding=(20,10)); header.pack(fill='x')
        ttk.Label(header,text='Forma3D',style='Title.TLabel').pack(side='left')
        ttk.Label(header,text='0.6.15').pack(side='left',padx=(8,0))
        ttk.Button(header,text='Base técnica',command=self.open_technical_library).pack(side='right')
        ttk.Button(header,text='Salvar projeto',command=self.save_project).pack(side='right',padx=6)
        ttk.Button(header,text='Abrir projeto',command=self.open_project).pack(side='right')
        self.status=tk.StringVar(value='Comece importando uma imagem ou PDF do móvel')
        ttk.Label(self,textvariable=self.status,style='Status.TLabel',padding=(10,6)).pack(fill='x',padx=18,pady=(0,6))
        self.export_panel=ttk.Frame(self,padding=(4,6,4,8))
        self.export_panel.pack(side='bottom',fill='x',padx=20)
        main=ttk.Panedwindow(self,orient='horizontal'); self.main_panel=main; main.pack(fill='both',expand=True,padx=18,pady=(0,8)); leftwrap=ttk.Frame(main,padding=5); right=ttk.Frame(main,padding=10); main.add(leftwrap,weight=0); main.add(right,weight=1); scroll=tk.Canvas(leftwrap,width=370,bg='#eef1f5',highlightthickness=0); bar=ttk.Scrollbar(leftwrap,orient='vertical',command=scroll.yview); scroll.configure(yscrollcommand=bar.set); bar.pack(side='right',fill='y'); scroll.pack(side='left',fill='both',expand=True); left=ttk.Frame(scroll,padding=5); win=scroll.create_window(0,0,window=left,anchor='nw'); left.bind('<Configure>',lambda e:scroll.configure(scrollregion=scroll.bbox('all'))); scroll.bind('<Configure>',lambda e:scroll.itemconfigure(win,width=e.width))
        ttk.Label(left,text='01  Importe a referência',style='Section.TLabel').pack(anchor='w'); self.ref=tk.Canvas(left,width=320,height=112,bg='white',highlightthickness=0); self.ref.pack(fill='x',pady=5); self.ref.create_text(160,56,text='Nenhuma imagem selecionada',fill='#607085')
        r=ttk.Frame(left); r.pack(fill='x'); ttk.Button(r,text='Importar imagem ou PDF',command=self.select).pack(side='left'); self.page=tk.StringVar(value='1'); ttk.Label(r,text='Pág.').pack(side='left',padx=(8,3)); ttk.Entry(r,textvariable=self.page,width=4).pack(side='left'); ttk.Button(r,text='Ver página',command=self.refresh_reference).pack(side='left',padx=3)
        views=ttk.Frame(left); views.pack(fill='x',pady=(3,2))
        ttk.Button(views,text='+ Outras vistas',command=self.add_views).pack(side='left')
        ttk.Button(views,text='Limpar vistas',command=self.clear_views).pack(side='left',padx=3)
        self.auto_generate=tk.BooleanVar(value=True)
        ttk.Checkbutton(left,text='Gerar ao importar',variable=self.auto_generate).pack(anchor='w')
        self.extra_views=[]; self.views_status=tk.StringVar(value='Frente, lateral e superior • mesmo móvel')
        ttk.Label(left,textvariable=self.views_status,wraplength=335).pack(anchor='w')
        self.reference_toggle=ttk.Button(left,text='Ajustes da referência',command=self.toggle_reference_options)
        self.reference_toggle.pack(anchor='w',pady=(5,2))
        self.reference_options=ttk.Frame(left)
        ttk.Label(self.reference_options,text='Cotas já confirmadas (opcional)').pack(anchor='w',pady=(3,2))
        metrics=ttk.Frame(self.reference_options); metrics.pack(fill='x'); self.user_dimensions={}
        for key,label in [('largura_mm','Largura'),('altura_mm','Altura'),('profundidade_mm','Profundidade')]:
            slot=ttk.Frame(metrics);slot.pack(side='left',fill='x',expand=True,padx=(0,3))
            ttk.Label(slot,text=label).pack(anchor='w')
            value=tk.StringVar(); self.user_dimensions[key]=value
            ttk.Entry(slot,textvariable=value,width=10).pack(fill='x')
        ttk.Label(self.reference_options,text='Observações sobre este desenho (opcional)').pack(anchor='w',pady=(7,2))
        self.instructions=tk.Text(self.reference_options,height=2,width=38,font=('Segoe UI',10),wrap='word',relief='flat')
        self.instructions.pack(fill='x')
        self.ai_btn=ttk.Button(left,text='Gerar 3D',style='Accent.TButton',command=self.run_ai); self.ai_btn.pack(fill='x',pady=6)
        self.manual_toggle=ttk.Button(left,text='Mostrar modelagem manual',command=self.toggle_manual)
        self.manual_toggle.pack(fill='x',pady=(4,5))
        self.manual_panel=ttk.Frame(left)
        ttk.Button(self.manual_panel,text='Mesa redonda por medidas',command=self.open_round_table).pack(fill='x',pady=(0,5))
        ttk.Button(self.manual_panel,text='Prévia de armário pelas cotas (mm)',command=self.quick_cabinet).pack(fill='x',pady=(0,5))
        ttk.Label(self.manual_panel,text='Modelo paramétrico • medidas em cm',style='Section.TLabel').pack(anchor='w',pady=(3,3))
        form=ttk.Frame(self.manual_panel); form.pack(fill='x')
        self.vars={}; defaults=asdict(Spec()); labels={'tipo':'Tipo','largura':'Largura','altura':'Altura','profundidade':'Profundidade','espessura':'Espessura','prateleiras':'Prateleiras / coluna','colunas':'Colunas','gavetas':'Gavetas (total)','portas':'Portas (total)','material':'Material'}
        for i,(k,label) in enumerate(labels.items()):
            row=i//2*2; col=i%2; ttk.Label(form,text=label).grid(row=row,column=col,sticky='w',padx=3); self.vars[k]=tk.StringVar(value=str(defaults[k])); vals=TYPES if k=='tipo' else ['MDF branco','MDF grafite','MDF cinza','Madeira'] if k=='material' else None
            ent=ttk.Combobox(form,textvariable=self.vars[k],values=vals,width=16,state='readonly' if k=='tipo' else 'normal') if vals else ttk.Entry(form,textvariable=self.vars[k],width=18); ent.grid(row=row+1,column=col,sticky='ew',padx=3,pady=(0,3)); form.columnconfigure(col,weight=1)
        self.fundo=tk.BooleanVar(value=True); ttk.Checkbutton(form,text='Com fundo',variable=self.fundo).grid(row=11,column=1,sticky='w'); self.confirm=tk.BooleanVar(value=False); ttk.Button(self.manual_panel,text='Gerar modelo manual',style='Accent.TButton',command=self.generate).pack(fill='x',pady=5)
        ttk.Label(right,text='02  Prévia do móvel',style='Section.TLabel').pack(anchor='w'); self.canvas=tk.Canvas(right,height=70,bg='#ffffff',highlightthickness=0); self.canvas.pack(fill='both',expand=True,pady=6); self.canvas.bind('<Configure>',lambda e:self.render()); self.canvas.bind('<ButtonPress-1>',self.drag_start); self.canvas.bind('<B1-Motion>',self.drag); self.hide=tk.BooleanVar(); rr=ttk.Frame(right); rr.pack(fill='x'); ttk.Checkbutton(rr,text='Ocultar frentes',variable=self.hide,command=self.render).pack(side='left'); ttk.Button(rr,text='Isométrica',command=lambda:self.view(.65,.38)).pack(side='right'); ttk.Button(rr,text='Superior',command=lambda:self.view(0,math.pi/2)).pack(side='right'); ttk.Button(rr,text='Frontal',command=lambda:self.view(0,0)).pack(side='right')
        self.details_actions=ttk.Frame(right)
        self.details=ScrollFrame(right,height=92); self.details.pack(fill='x',pady=(4,0))
        self.questions_panel=ttk.Frame(self.details.body,padding=(3,4)); self.questions_panel.pack(fill='x')
        self.answers={}; self.cabinet_inputs={}; self.cabinet_mode=False; self.preview_meta=None; self.visual_draft=None; self.reference_preview=None
        self.notes=tk.Text(self.details.body,height=4,wrap='word',font=('Segoe UI',10),relief='flat'); self.notes.pack(fill='x',pady=(4,8)); self.details.bind_wheel(self.notes); self.note('Selecione uma imagem ou PDF cotado. Com Gerar ao importar ligado, a análise começa sozinha. Confira o modelo antes de exportar.')
        export_panel=self.export_panel
        ttk.Label(export_panel,text='03  Exportação',style='Section.TLabel').pack(anchor='w')
        ttk.Checkbutton(export_panel,text='Conferi as medidas e hipóteses',variable=self.confirm).pack(anchor='w')
        rr=ttk.Frame(export_panel); rr.pack(fill='x'); self.format=tk.StringVar(value='SKP moderno'); ttk.Combobox(rr,values=['SKP moderno','SKP legado','DXF faces','DXF 3D','DXF 2D','STL','PDF vistas','CSV peças','Pacote completo'],textvariable=self.format,state='readonly',width=19).pack(side='left'); self.export_button=ttk.Button(rr,text='Exportar',style='Accent.TButton',command=self.export); self.export_button.pack(side='left',padx=8)
        st.configure('Analysis.Horizontal.TProgressbar',background='#2563a6',troughcolor='#dbe3ed',borderwidth=0,thickness=12)
        st.configure('Activity.Horizontal.TProgressbar',background='#78a7d5',troughcolor='#dbe3ed',borderwidth=0,thickness=4)
        self.progress_panel=ttk.Frame(self,padding=(20,5,20,10))
        top=ttk.Frame(self.progress_panel); top.pack(fill='x')
        self.progress_title=tk.StringVar(value='Preparando análise')
        self.progress_time=tk.StringVar(value='00:00')
        ttk.Label(top,textvariable=self.progress_title,font=('Segoe UI',11,'bold')).pack(side='left')
        ttk.Label(top,textvariable=self.progress_time).pack(side='right')
        self.progress_bar=ttk.Progressbar(self.progress_panel,mode='determinate',maximum=5,style='Analysis.Horizontal.TProgressbar')
        self.progress_bar.pack(fill='x',pady=(5,3))
        self.activity_bar=ttk.Progressbar(self.progress_panel,mode='indeterminate',style='Activity.Horizontal.TProgressbar')
        self.activity_bar.pack(fill='x')
        self.progress_detail=tk.StringVar(value='')
        self.progress_detail_label=ttk.Label(self.progress_panel,textvariable=self.progress_detail,wraplength=680)
        self.progress_started=None; self.progress_timer=None; self.ai_session={}
        for v in [*self.vars.values(),self.fundo]: v.trace_add('write',self.changed)
    def open_round_table(self):
        if self.busy: return self.error('Aguarde a análise atual antes de gerar outro modelo.')
        existing=getattr(self,'round_window',None)
        if existing is not None and existing.winfo_exists():
            existing.lift(); return
        dialog=tk.Toplevel(self); self.round_window=dialog
        dialog.title('Mesa redonda por medidas')
        dialog.transient(self); dialog.resizable(False,False)
        form=ttk.Frame(dialog,padding=14); form.pack(fill='both',expand=True)
        ttk.Label(form,text='Mesa com pedestal central',style='Section.TLabel').grid(row=0,column=0,columnspan=2,sticky='w')
        ttk.Label(form,text='Digite as seis cotas. Sem unidade, o valor é em mm.').grid(row=1,column=0,columnspan=2,sticky='w',pady=(2,8))
        self.round_fields={}; first=None
        previous=getattr(self,'round_values',{})
        for i,(key,label) in enumerate(TABLE_FIELDS.items(),2):
            ttk.Label(form,text=label).grid(row=i,column=0,padx=(0,12),pady=2,sticky='w')
            value=tk.StringVar(value=previous.get(key,'')); self.round_fields[key]=value
            entry=ttk.Entry(form,textvariable=value,width=16)
            entry.grid(row=i,column=1,sticky='ew')
            if first is None: first=entry
        error=tk.StringVar()
        ttk.Label(form,textvariable=error,wraplength=330,foreground='#9b341d').grid(row=8,column=0,columnspan=2,sticky='w',pady=(4,0))
        def generate():
            if self.busy:
                error.set('Aguarde a análise anterior.'); return
            entered={k:v.get() for k,v in self.round_fields.items()}
            try: model=manual_round_table(entered)
            except ValueError as e:
                error.set(str(e)); return
            self.round_values=entered
            self.analysis_revision+=1
            self.ai_session={}
            self.progress_begin(False)
            self.ai_result(model,self.analysis_revision,{})
            dialog.destroy()
        self.round_submit=ttk.Button(form,text='Gerar prévia',command=generate,style='Accent.TButton')
        self.round_submit.grid(row=9,column=0,sticky='w',pady=(8,0))
        ttk.Button(form,text='Cancelar',command=dialog.destroy).grid(row=9,column=1,sticky='e',pady=(8,0))
        dialog.bind('<Escape>',lambda e:dialog.destroy())
        dialog.bind('<Return>',lambda e:generate())
        first.focus_set()

    def open_technical_library(self):
        from technical_ui import show_technical_library
        show_technical_library(self)

    def toggle_reference_options(self):
        if self.reference_options.winfo_manager():
            self.reference_options.pack_forget()
            self.reference_toggle.configure(text='Ajustes da referência')
        else:
            self.reference_options.pack(fill='x',before=self.ai_btn)
            self.reference_toggle.configure(text='Ocultar ajustes da referência')

    def toggle_manual(self):
        if self.manual_panel.winfo_manager():
            self.manual_panel.pack_forget()
            self.manual_toggle.configure(text='Mostrar modelagem manual')
        else:
            self.manual_panel.pack(fill='x',pady=(0,5))
            self.manual_toggle.configure(text='Ocultar modelagem manual')
            scroll=self.manual_panel.master.master
            self.update_idletasks()
            if isinstance(scroll,tk.Canvas):
                scroll.yview_moveto(1)

    def progress_begin(self,setup):
        self.progress_started=time.monotonic()
        self.progress_panel.pack(fill='x',before=self.main_panel)
        self.progress_bar.pack(fill='x',pady=(5,3))
        self.activity_bar.pack(fill='x')
        self.progress_detail_label.pack(anchor='w',pady=(5,0))
        self.progress_bar['value']=0
        self.progress_title.set('Análise local em andamento')
        self.progress_detail.set('Preparação inicial do motor e modelo.' if setup else 'Processando as informações já disponíveis.')
        self.activity_bar.start(35)
        self.progress_tick()
    def progress_tick(self):
        self.progress_timer=None
        if self.progress_started is None: return
        seconds=int(time.monotonic()-self.progress_started)
        self.progress_time.set(f'Tempo decorrido: {seconds//60:02d}:{seconds%60:02d}')
        self.progress_timer=self.after(500,self.progress_tick)
    def progress_stage(self,msg,revision):
        if not self.busy or revision!=self.analysis_revision: return
        phases={'1/5':('Leitura de cotas (OCR)',0),'2/5':('Interpretação das vistas',1),'3/5':('Construção das peças',2),'4/5':('Revisão geométrica',3),'5/5':('Validação final',4)}
        prefix=msg.split(' ',1)[0]
        if prefix in phases:
            title,value=phases[prefix]; self.progress_title.set(prefix+' • '+title); self.progress_bar['value']=value
        self.progress_detail.set(msg.split(' • ',1)[-1]+' — processando localmente.')
        self.status.set('Processando no computador • a barra mostra as etapas, não o tempo restante')
    def progress_finish(self,state):
        self.activity_bar.stop()
        for widget in (self.progress_bar,self.activity_bar,self.progress_detail_label): widget.pack_forget()
        if self.progress_timer is not None: self.after_cancel(self.progress_timer); self.progress_timer=None
        if self.progress_started is not None:
            elapsed=time.monotonic()-self.progress_started
            if elapsed<.1:
                self.progress_time.set('Tempo decorrido: menos de 0,1 s')
            elif elapsed<10:
                self.progress_time.set(f'Tempo decorrido: {elapsed:.1f} s'.replace('.',','))
            else:
                seconds=int(elapsed)
                self.progress_time.set(f'Tempo decorrido: {seconds//60:02d}:{seconds%60:02d}')
        self.progress_started=None
        if state=='success':
            self.progress_bar['value']=5; self.progress_title.set('5/5 • Análise concluída'); self.progress_detail.set('Confira o modelo antes de exportar.')
        elif state=='questions':
            self.progress_title.set('Análise precisa de informações'); self.progress_detail.set('Responda nos campos abaixo da prévia.')
        elif state=='stale':
            self.progress_panel.pack_forget()
        else:
            self.progress_title.set('Análise interrompida'); self.progress_detail.set('Consulte o motivo apresentado nas observações.')

    def clear_model(self):
        self.parts=[]; self.spec=None; self.preview_meta=None; self.visual_draft=None; self.confirm.set(False); self.render()
    def changed(self,*args):
        self.reference_focus()
        self.analysis_revision+=1; self.ai_session={}; self.clear_questions(); self.ai_btn.configure(text='Gerar 3D'); self.clear_model()
    def note(self,t): self.notes.delete('1.0','end'); self.notes.insert('1.0',t)
    def select(self):
        if self.busy: return self.error('Aguarde a análise atual antes de trocar a referência.')
        f=filedialog.askopenfilename(filetypes=[('Referências','*.png *.jpg *.jpeg *.webp *.bmp *.pdf')])
        if f:
            self.extra_views=[]; self.views_status.set('Frente, lateral e superior • mesmo móvel')
            for value in self.user_dimensions.values(): value.set('')
            self.instructions.delete('1.0','end')
            if self.reference_options.winfo_manager(): self.toggle_reference_options()
            if self.manual_panel.winfo_manager(): self.toggle_manual()
            self.path=f; self.page.set('1'); self.refresh_reference()
            if self.im is not None and self.auto_generate.get():
                if Path(f).suffix.lower()=='.pdf' and not (caption_route(self.im) or getattr(self.im,'info',{}).get('forma3d_native_panel')):
                    inferred_page=unique_parts_table_page(f)
                    if inferred_page:
                        self.page.set(str(inferred_page))
                        self.refresh_reference()
                if self.im is not None and (caption_route(self.im) or not needs_setup()): self.run_ai()
    def add_views(self):
        if self.busy: return self.error('Aguarde a análise atual antes de adicionar outras vistas.')
        if self.im is None: return self.error('Selecione a vista principal primeiro.')
        files=filedialog.askopenfilenames(title='Outras vistas do mesmo móvel • até 3 arquivos',filetypes=[('Referências','*.png *.jpg *.jpeg *.webp *.bmp *.pdf')])
        allowed=3-len(self.extra_views)
        if len(files)>allowed: return self.error(f'Limite de três vistas adicionais. Ainda cabem {allowed}.')
        additional=[]
        try:
            for file in files:
                pic,txt,_=load_reference(file,0);additional.append((pic,txt))
        except Exception as e: return self.error(e)
        if not additional: return
        self.extra_views.extend(additional)
        self.changed(); self.views_status.set(f'{1+len(self.extra_views)} vistas do móvel • PDFs extras usam a primeira página')
        return True
    def add_requested_views(self):
        shape_pending=(self.visual_draft or {}).get('shape_needs_reference') is True
        written=self.ai_session.get('cabinet_answers',{}) if shape_pending else {}
        typed={key:value for key,value in written.items()
               if key in ('largura_mm','altura_mm','profundidade_mm')}
        if self.add_views():
            # The reference is the same; retain only the external values the
            # person typed. Facts and geometry are recomputed with the new view.
            if typed:
                self.ai_session['cabinet_answers']=typed
            self.run_ai()
    def clear_views(self):
        if not self.extra_views: return
        if self.busy: return self.error('Aguarde a análise atual.')
        self.extra_views.clear();self.changed()
        self.views_status.set('Frente, lateral e superior • mesmo móvel')
    def refresh_reference(self):
        if not self.path:return
        self.reference_focus()
        self.reference_revision+=1; self.analysis_revision+=1; self.ai_session={}; self.clear_questions(); self.ai_btn.configure(text='Gerar 3D'); self.clear_model(); self.im=None
        self.note('Nova referência. A análise começa automaticamente se a opção estiver ligada.')
        for v in self.vars.values(): v.set('')
        self.fundo.set(False)
        try:
            self.im,self.text,n=load_reference(self.path,int(self.page.get())-1); im=self.im.copy(); im.thumbnail((310,105)); self.thumb=ImageTk.PhotoImage(im); self.ref.delete('all'); self.ref.create_image(160,56,image=self.thumb); self.status.set(f'Referência: {Path(self.path).name} • {n} página(s)'); self.confirm.set(False)
        except Exception as e: self.im=None; self.error(e)
        self.render()
    def reference_focus(self,box=None):
        if not hasattr(self,'ref'):return
        self.ref.delete('cota_foco')
        if not (isinstance(box,(list,tuple)) and len(box)==4 and getattr(self,'thumb',None)):
            return
        x1,y1,x2,y2=box
        if not (0<=x1<x2<=1 and 0<=y1<y2<=1):return
        w,h=self.thumb.width(),self.thumb.height()
        cx,cy=160-w/2,56-h/2
        self.ref.create_rectangle(cx+x1*w,cy+y1*h,cx+x2*w,cy+y2*h,
                                  outline='#cf741a',width=2,tags=('cota_foco',))
    def error(self,e): self.status.set('Não concluído'); messagebox.showerror('Forma3D',str(e))
    def clear_questions(self):
        for panel in (self.questions_panel,self.details_actions):
            for child in panel.winfo_children(): child.destroy()
        self.details_actions.pack_forget()
        self.details.canvas.configure(height=92)
        self.resume_btn=None; self.preview_btn=None
        self.answers={}; self.cabinet_inputs={}; self.cabinet_mode=False; self.round_missing_inputs={}
        self.details.canvas.yview_moveto(0)
    def show_detail_actions(self, height):
        self.details.canvas.configure(height=height)
        self.details_actions.pack(side='bottom',fill='x',before=self.details)


    def show_coded_table_unit(self,report,revision):
        from coded_panel_table import entries
        self.clear_questions()
        self.clear_model()
        self.show_detail_actions(125)
        ttk.Label(self.questions_panel,text='A lista de pe?as usa mil?metros?',
                  style='Section.TLabel').pack(anchor='w')
        self.status.set(f"{len(report['rows'])} linhas lidas. Unidade n?o indicada na lista.")
        self.note('Confira a unidade no documento. Nenhuma chapa ? gerada antes da confirma??o.')
        def confirm_mm():
            if revision!=self.analysis_revision:
                return
            if messagebox.askyesno('Unidade da lista','Voc? confirma que as tr?s dimens?es da lista est?o em mm?'):
                self.show_pdf_caption_items(entries(report,'mm'),revision)
        ttk.Button(self.details_actions,text='Confirmar mil?metros',command=confirm_mm,
                   style='Accent.TButton').pack(side='left')
        self.progress_finish('questions')

    def show_outline_unit(self,report,revision):
        from cabinet_outline_anchors import reference_entries
        self.clear_questions()
        self.clear_model()
        self.show_detail_actions(125)
        ttk.Label(self.questions_panel,text='Confirme a unidade da prancha',
                  style='Section.TLabel').pack(anchor='w')
        ttk.Label(self.questions_panel,text='O desenho tem cotas gerais, mas a unidade não está escrita como texto.',wraplength=345).pack(anchor='w')
        choices=ttk.Combobox(self.questions_panel,values=['m','cm','mm'],state='readonly',width=10)
        choices.pack(anchor='w')
        def apply_unit():
            if revision!=self.analysis_revision or self.busy:
                return
            if not choices.get():
                return self.error('Escolha m, cm ou mm para confirmar as cotas.')
            items=reference_entries(report,choices.get())
            if not items:
                return self.error('Esta unidade não é compatível com o volume cotado do armário.')
            self.show_pdf_caption_items(items,revision)
        ttk.Button(self.details_actions,text='Confirmar unidade',command=apply_unit,
                   style='Accent.TButton').pack(side='left')
        self.status.set('Largura, profundidade e altura localizadas. Confirme a unidade.')
        compact={ev['axis']:ev['printed'] for ev in report['evidence']}
        self.note('Cotas impressas: '+', '.join(f"{axis} {value}" for axis,value in compact.items()))
        self.progress_finish('questions')


    def export_drawer_box_review(self, evidence, still_selected):
        from drawer_box_review import BOTTOM_QUESTION, assemble, save
        if not still_selected() or not evidence:
            return
        if not messagebox.askyesno(
                'Conferir caixa da gaveta',
                'A traseira fica entre as laterais e o fundo encaixa entre as laterais, à frente da traseira? '
                'Confirme no desenho antes de continuar. O SKP é só da caixa, sem frente ou ferragens, e não serve para fabricação.',
                parent=self) or not still_selected():
            return
        raw=simpledialog.askstring(
                'Altura do fundo em mm',BOTTOM_QUESTION+' Digite 0 somente se estiver rente.',parent=self)
        if raw is None or not still_selected():
            return
        raw=raw.strip()
        if not re.fullmatch(r'[0-9]{1,5}(?:[.,][0-9]{1,3})?',raw):
            return self.error('Informe a altura em mm, sem unidade. Use 0 somente se estiver rente.')
        confirmation=dict(topology_confirmed=True,bottom_offset_mm=float(raw.replace(',','.')))
        try:
            assemble(evidence,**confirmation)
            folder=filedialog.askdirectory(title='Pasta do SKP de revisão da caixa',parent=self)
            if not folder or not still_selected():
                return
            path=save(folder,evidence,**confirmation)
        except (KeyError,OSError,ValueError,RuntimeError) as exc:
            return self.error(exc)
        messagebox.showinfo('Caixa da gaveta para revisão',f'SKP salvo: {path.name}',parent=self)

    def export_ucad_shelf_review(self, evidence, still_selected):
        from ucad_shelf_review import position_shelves, save_review
        if not still_selected() or not messagebox.askyesno(
                'Prateleiras para revisão',
                'As quatro prateleiras ficam rentes à frente das laterais, sem recuo? '
                'Confirme no desenho ou no móvel. O SKP incluirá só as prateleiras e não serve para fabricação.',
                parent=self) or not still_selected():
            return
        raw=simpledialog.askstring('Alturas das quatro prateleiras',
                'Informe em mm as alturas das faces inferiores a partir da base externa do móvel. '
                'Separe as quatro alturas com ponto e vírgula, da menor para a maior.',parent=self)
        if raw is None or not still_selected():
            return
        try:
            position_shelves(evidence,raw,flush_confirmed=True)
            folder=filedialog.askdirectory(title='Pasta do SKP de revisão',parent=self)
            if not folder or not still_selected():
                return
            path=save_review(folder,evidence,raw,flush_confirmed=True)
        except (KeyError,OSError,ValueError,RuntimeError) as exc:
            return self.error(exc)
        messagebox.showinfo('Prateleiras para revisão',f'SKP salvo: {path.name}',parent=self)

    def export_kreg_fixed_review(self, evidence, still_selected):
        from inch_fixed_shelf_diagnostic import position_fixed, save_review
        if not still_selected():
            return
        raw=simpledialog.askstring('Alturas das duas prateleiras fixas',
                'Informe, em mm, as alturas das faces inferiores, medidas desde a base das laterais. '
                'Separe por ponto e vírgula, da menor para a maior. '
                'Somente as duas chapas fixas serão salvas, para revisão, não para fabricação.',parent=self)
        if raw is None or not still_selected():
            return
        try:
            position_fixed(evidence,raw)
            folder=filedialog.askdirectory(title='Pasta do SKP de revisão',parent=self)
            if not folder or not still_selected():
                return
            path=save_review(folder,evidence,raw)
        except (KeyError,OSError,ValueError,RuntimeError) as exc:
            return self.error(exc)
        messagebox.showinfo('Prateleiras fixas para revisão',f'SKP salvo: {path.name}',parent=self)

    def export_dado_shelf_review(self, evidence, still_selected):
        from classic_oak_dado_review import place_for_review, save_review
        if not still_selected() or not messagebox.askyesno(
                'Conferir topo das chapas',
                'A face superior de cada prateleira coincide com o topo cotado do encaixe? '
                'Se estiver abaixo ou sem confirmação, não prossiga. O SKP contém só as chapas, para revisão.',
                parent=self) or not still_selected():
            return
        raw=simpledialog.askstring('Espessura real das quatro chapas',
                'Informe a espessura medida, igual para as quatro prateleiras, em mm.',parent=self)
        if raw is None or not still_selected():
            return
        try:
            place_for_review(evidence,raw,top_aligned=True)
            folder=filedialog.askdirectory(title='Pasta do SKP de revisão',parent=self)
            if not folder or not still_selected():
                return
            path=save_review(folder,evidence,raw,top_aligned=True)
        except (KeyError,OSError,ValueError,RuntimeError) as exc:
            return self.error(exc)
        messagebox.showinfo('Prateleiras para revisão',f'SKP salvo: {path.name}',parent=self)

    def show_pdf_caption_items(self, items, revision):
        self.clear_questions()
        self.clear_model()
        self.show_detail_actions(124)
        inventory=any(e.get('cut_list_unpositioned') for e in items)
        inventory_kind='Listas de estoque lidas da imagem' if any(e.get('raster_stock_review') for e in items) else 'Listas de peças cotadas no PDF'
        ttk.Label(self.questions_panel,text=inventory_kind if inventory else 'Móveis e trechos cotados nesta página',
                  style='Section.TLabel').pack(anchor='w')
        ttk.Label(self.questions_panel,text='Sem posição de montagem confirmada' if inventory else page_summary(items),wraplength=360).pack(anchor='w')
        labels=[f"{i}. {entry['label']}" for i,entry in enumerate(items,1)]
        menu=ttk.Combobox(self.questions_panel,values=labels,state='readonly',width=43)
        menu.set('Escolha o item para conferir')
        menu.pack(fill='x',pady=(4,0))
        verified_details={i:e['auto_details'] for i,e in enumerate(items) if e.get('auto_details')}
        positions={}
        drawer_drafts={}
        pending_views={}
        messages={i:'Vistas cotadas localizadas neste PDF. '+result['caption_detail']['note']
                  for i,result in verified_details.items()}
        def export_selected():
            index=menu.current()
            if revision!=self.analysis_revision or self.busy or not 0<=index<len(items):return
            if index in drawer_drafts:
                return self.export()
            if evidence:=items[index].get('dado_review_answers'):
                return self.export_dado_shelf_review(evidence,lambda:
                    revision==self.analysis_revision and not self.busy and menu.current()==index)
            if evidence:=items[index].get('kreg_fixed_answers'):
                return self.export_kreg_fixed_review(evidence,lambda:
                    revision==self.analysis_revision and not self.busy and menu.current()==index)
            if evidence:=items[index].get('ucad_shelf_answers'):
                return self.export_ucad_shelf_review(evidence,lambda:
                    revision==self.analysis_revision and not self.busy and menu.current()==index)
            if any(items[index].get(key) for key in ('hardware_note','bookcase_unverified','cut_list_unpositioned','projection_unverified')):
                return
            bookcase=items[index].get('bookcase_review')
            shaker=items[index].get('shaker_shelf_review')
            if bookcase or shaker:
                if bookcase:
                    import stock_bookcase_review
                    title='Salvar estante para revisão'
                    if bookcase.get('review_layout')==stock_bookcase_review.LAYOUT:
                        save_model=stock_bookcase_review.save_model
                        notice='O SKP inclui seis chapas nominais, sem arredondamentos, ferragens ou furos.'
                    else:
                        from pine_bookcase_review import save_model
                        notice='O SKP inclui oito chapas. A espessura do fundo é nominal. Não inclui ferragens ou furos.'
                    result_title='Estante de revisão'
                else:
                    from shaker_shelf_qa import save_model
                    title='Salvar prateleiras para revisão'
                    notice='O SKP inclui apenas as duas prateleiras posicionadas, sem o restante do armário.'
                    result_title='Prateleiras para revisão'
                def active():
                    return revision==self.analysis_revision and not self.busy and menu.current()==index
                if not messagebox.askyesno(title,
                    notice+' Não serve para fabricação. Salvar?',parent=self) or not active():
                    return
                folder=filedialog.askdirectory(title='Pasta do SKP de revisão',parent=self)
                if not folder or not active():
                    return
                try:
                    path=save_model(bookcase or shaker,Path(folder))
                except (OSError,ValueError,RuntimeError) as exc:
                    return self.error(exc)
                messagebox.showinfo(result_title,f'SKP salvo: {path.name}',parent=self)
                return
            if evidence:=items[index].get('drawer_measurements'):
                return self.export_drawer_box_review(evidence,lambda:
                    revision==self.analysis_revision and not self.busy and menu.current()==index)

            if index in positions:
                from positioned_shelf_review import save
                if not messagebox.askyesno('Salvar prateleira posicionada',
                    'Este SKP contém só a prateleira, usando os recuos que você informou. Não inclui o armário nem serve para fabricação. Salvar?',parent=self):
                    return
                folder=filedialog.askdirectory(title='Pasta do SKP de revisão',parent=self)
                if not folder or revision!=self.analysis_revision or menu.current()!=index:
                    return
                try:
                    path=save(positions[index],folder)
                except (KeyError,OSError,ValueError,RuntimeError) as exc:
                    return self.error(exc)
                messagebox.showinfo('Prateleira posicionada para revisão',f'SKP salvo: {path.name}',parent=self)
                return
            if index not in verified_details:
                return self.export_reference_volume()
            result=verified_details[index]
            tag=items[index]['linked_caption'][0]['caption_link']['id']
            if not messagebox.askyesno('Salvar peças para revisão',
                'O arquivo inclui só as peças cotadas. Não é o móvel completo nem serve para fabricação. Salvar?',parent=self):
                return
            folder=filedialog.askdirectory(title='Pasta do SKP para revisão',parent=self)
            if not folder:return
            try:
                path=write_linked_review(result,tag,Path(folder))
            except (OSError,ValueError,RuntimeError) as exc:
                return self.error(exc)
            messagebox.showinfo('Peças para revisão',f'SKP salvo: {path.name}',parent=self)
        export_ref=ttk.Button(self.details_actions,text='Salvar volume de referência (.skp)',
                              command=export_selected,state='disabled')
        export_ref.pack(side='left',pady=(4,0))
        verified={}
        def confirm_order():
            index=menu.current()
            if revision!=self.analysis_revision or self.busy or not 0<=index<len(items):return
            vals=items[index].get('axis_order_mm')
            if not vals:return
            entry=items[index]
            order=entry.get('axis_order')
            if not order:
                listed=' × '.join(f'{v:g}' for v in vals)
                order=simpledialog.askstring('Confirmar ordem das cotas',
                         f'A legenda indica {listed} mm. Digite as letras na ordem em que as medidas aparecem.\nL = largura, A = altura, P = profundidade. Exemplo: LAP.',parent=self)
            if order is None or revision!=self.analysis_revision or menu.current()!=index:return
            order=''.join(order.lower().split())
            if not catalog_volume('estante',vals,order):
                return self.error('Informe L, A e P uma vez cada, na ordem da legenda.')
            scope=None
            if entry.get('scope_required'):
                single=messagebox.askyesnocancel('O que a legenda mede?',
                        'Essas três cotas são de uma estante só?\n\nSim: uma estante.\nNão: o conjunto todo.',parent=self)
                if single is None or revision!=self.analysis_revision or menu.current()!=index:return
                scope='unidade' if single else 'conjunto'
            verified[index]=catalog_volume('estante',vals,order,scope)
            selected(None)
        axis_btn=ttk.Button(self.questions_panel,text='Confirmar cotas da estante',command=confirm_order,state='disabled')
        axis_btn.pack(anchor='w',pady=(4,0))
        def confirm_rabbeted_drawer():
            from underlaid_drawer_review import draft_from_stock
            index=menu.current()
            if revision!=self.analysis_revision or self.busy or not 0<=index<len(items): return
            if not (stock:=items[index].get('rabbet_drawer_stock')): return
            detail=items[index].get('rabbet_drawer_detail')
            answers=ask_rabbeted_drawer(self,detail) if detail else ask_rabbeted_drawer(self)
            if answers is None or revision!=self.analysis_revision or menu.current()!=index:return
            try:
                draft=draft_from_stock(stock,*answers,topology_confirmed=True,detail=detail)
            except ValueError as exc:
                return self.error(exc)
            drawer_drafts[index]=draft
            selected(None)
        rabbet_btn=None
        if any(e.get('rabbet_drawer_stock') for e in items):
            rabbet_btn=ttk.Button(self.questions_panel,text='Conferir caixa com rebaixos',
                                  command=confirm_rabbeted_drawer,state='disabled')
            rabbet_btn.pack(anchor='w',pady=(4,0))
        def confirm_shelf():
            from cabinet_shelf_anchors import build
            index=menu.current()
            if revision!=self.analysis_revision or self.busy or not 0<=index<len(items):return
            entry=items[index]
            if not entry.get('shelf'):return
            answer=simpledialog.askstring('Largura da prateleira',
                'Informe a largura da própria prateleira em mm, sem usar a medida do vão.',parent=self)
            if answer is None or revision!=self.analysis_revision or menu.current()!=index:return
            candidate=build(entry['shelf'],answer,*entry['cabinet_extents'][:2])
            if not candidate:return self.error('Informe uma largura válida menor que a largura do armário.')
            verified[index]=candidate
            positions.pop(index,None)
            height=entry['shelf'].get('checked_height_mm')
            messages[index]='A largura foi informada por você; profundidade e espessura vieram do detalhe. '
            if height is not None:
                messages[index]+=f'Altura da face inferior: {height:g} mm acima da base. O SKP ainda é avulso; posição em planta não confirmada.'
            else:
                messages[index]+='A posição no móvel não foi definida.'
            selected(None)

        def confirm_shelf_offsets():
            from positioned_shelf_review import apply
            index=menu.current()
            if revision!=self.analysis_revision or self.busy or not 0<=index<len(items):return
            original=verified.get(index)
            entry=items[index]
            if not original or not entry.get('shelf',{}).get('checked_height_mm'):return
            prev=positions.get(index,{}).get('model',{}).get('pieces',[{}])[0].get('origin_mm')
            values=ask_shelf_offsets(self,tuple(str(x) for x in prev[:2]) if prev else ('',''))
            if values is None or revision!=self.analysis_revision or menu.current()!=index:return
            candidate=apply(entry,original,*values)
            if not candidate:
                return self.error('Informe as duas distâncias positivas. A peça deve ficar dentro do volume externo.')
            positions[index]=candidate
            selected(None)
        shelf_btn=None
        place_btn=None
        if any(entry.get('shelf') for entry in items):
            shelf_btn=ttk.Button(self.questions_panel,text='Informar largura da prateleira',
                                 command=confirm_shelf,state='disabled')
            shelf_btn.pack(anchor='w',pady=(4,0))
            place_btn=ttk.Button(self.questions_panel,text='Informar posição em planta',
                                 command=confirm_shelf_offsets,state='disabled')
            place_btn.pack(anchor='w',pady=(4,0))
        front_btn=None
        def confirm_front_width():
            from gav_vector_fronts import panel
            index=menu.current()
            if revision!=self.analysis_revision or self.busy or not 0<=index<len(items):return
            entry=items[index]
            if not entry.get('drawer_front'):return
            answer=simpledialog.askstring('Largura da frente',
                'Informe a largura em mm da pr\xf3pria frente da gaveta, n\xe3o a largura geral do m\xf3vel.',parent=self)
            if answer is None or revision!=self.analysis_revision or menu.current()!=index:return
            draft=panel(entry['drawer_front'],answer)
            if not draft:return self.error('Informe uma largura v\xe1lida em mil\xedmetros.')
            verified[index]=draft
            width=reference_box(draft)[1][0]
            messages[index]=entry['note'].split(' Informe')[0]+f' Largura informada por voc\xea: {width:g} mm. Chapa avulsa de revis\xe3o; n\xe3o serve para fabrica\xe7\xe3o.'
            selected(None)
        if any(entry.get('drawer_front') for entry in items):
            front_btn=ttk.Button(self.questions_panel,text='Informar largura da frente',
                                command=confirm_front_width,state='disabled')
            front_btn.pack(anchor='w',pady=(4,0))
        def attach_drawer():
            index=menu.current()
            if revision!=self.analysis_revision or self.busy or not 0<=index<len(items):return
            ready=items[index].get('linked_caption')
            if not ready:return
            files=filedialog.askopenfilenames(title='PDFs cotados deste gaveteiro',filetypes=[('PDF','*.pdf')],parent=self)
            if not files or revision!=self.analysis_revision or menu.current()!=index:return
            if len(files)>3:return self.error('Selecione até três PDFs de detalhe.')
            try:
                tagged=[load_reference(file,0)[0].info.get('forma3d_tagged_native_view') for file in files]
                # A single valid view can be held while the same item stays in this analysis.
                # Choosing a fresh pair starts over, without erasing the last valid model on error.
                pending=pending_views.get(index, [])
                incoming=([*pending,*tagged] if len(tagged)==1 and tagged[0] not in pending else tagged)
                result,_=combine_drawer_views(ready,incoming,keep_single=True)
            except (OSError,ValueError,RuntimeError) as exc:
                return self.error(exc)
            accepted=result.get('caption_verified_views') and result['questions']==[DRAWER_DETAIL_NEXT]
            if accepted:
                verified_details[index]=result
                pending_views.pop(index,None)
                messages[index]=result['caption_detail']['note']
            elif result.get('caption_pending_view_pair'):
                if index not in verified_details:
                    pending_views[index]=tagged
                    messages[index]='Vista guardada para este gaveteiro. '+result['questions'][0]
                else:
                    messages[index]='A prévia anterior foi mantida. Para substituí-la, selecione as duas vistas juntas.'
            else:
                messages[index]='Vistas não combinadas: '+result['questions'][0]
            selected(None)
        attach_btn=ttk.Button(self.questions_panel,text='Adicionar vistas cotadas do gaveteiro',
                              command=attach_drawer,state='disabled')
        attach_btn.pack(anchor='w',pady=(4,0))
        def review_selected():
            index=menu.current()
            if revision!=self.analysis_revision or self.busy or not 0<=index<len(items):return
            entry=items[index]
            detail=verified_details.get(index)
            draft=drawer_drafts.get(index) or positions.get(index) or (detail['visual_draft'] if detail else verified.get(index,entry['draft']))
            if index in drawer_drafts:
                return messagebox.showinfo(entry['label'],'\n'.join(draft['model']['warnings']),parent=self)
            if entry.get('drawer_measurements'):
                from drawer_box_review import BOTTOM_QUESTION
                messagebox.showinfo(entry['label'],entry['note']+'\n\nConfirme o encaixe no desenho. '
                                    + BOTTOM_QUESTION,parent=self)
                return
            messagebox.showinfo(entry['label'],review_text(entry,draft,bool(detail)),parent=self)
        review_btn=ttk.Button(self.questions_panel,text='Revisar o que falta',
                              command=review_selected,state='disabled')
        review_btn.pack(anchor='w',pady=(4,0))
        def selected(_event):
            if revision!=self.analysis_revision or self.busy:return
            index=menu.current()
            if not 0<=index<len(items):return
            entry=items[index]
            detail=verified_details.get(index)
            draft=drawer_drafts.get(index) or positions.get(index) or (detail['visual_draft'] if detail else verified.get(index,entry['draft']))
            blank=(draft or {}).get('native_reference_volume')=='chapa'
            drawer=entry.get('drawer_measurements')
            bookcase=entry.get('bookcase_review')
            shaker=entry.get('shaker_shelf_review')
            height_answers=entry.get('ucad_shelf_answers') or entry.get('kreg_fixed_answers')
            dado=entry.get('dado_review_answers')
            export_ref.configure(text='Exportar prévia da gaveta' if index in drawer_drafts else
                                 'Salvar estante para revisão (.skp)' if bookcase else
                                 'Informar alturas e salvar revisão (.skp)' if height_answers else
                                 'Informar espessura e salvar revisão (.skp)' if dado else
                                 'Salvar prateleiras para revisão (.skp)' if shaker else
                                 'Salvar caixa para revisão (.skp)' if drawer else
                                 'Salvar prateleira posicionada (.skp)' if index in positions else
                                 'Salvar peças para revisão (.skp)' if detail else
                                 'Salvar chapa para revisão (.skp)' if blank else 'Salvar volume de referência (.skp)')
            export_ref.state(['!disabled' if index in drawer_drafts or bookcase or shaker or height_answers or dado or drawer or index in positions or detail or reference_box(draft) else 'disabled'])
            axis_btn.state(['!disabled' if entry.get('axis_order_mm') else 'disabled'])
            if rabbet_btn: rabbet_btn.state(['!disabled' if entry.get('rabbet_drawer_stock') else 'disabled'])
            attach_btn.state(['!disabled' if entry.get('linked_caption') else 'disabled'])
            if front_btn: front_btn.state(['!disabled' if entry.get('drawer_front') else 'disabled'])
            if shelf_btn: shelf_btn.state(['!disabled' if entry.get('shelf') else 'disabled'])
            if place_btn: place_btn.state(['!disabled' if index in verified and entry.get('shelf',{}).get('checked_height_mm') else 'disabled'])
            review_btn.state(['!disabled'])
            self.reference_focus(entry['focus'])
            if draft:
                self.show_visual_draft(draft,revision)
                if index in drawer_drafts:
                    self.status.set(f"{len(draft['model']['pieces'])} peças da gaveta prontas para revisão")
                    self.note('\n'.join(draft['model']['warnings']))
                    return
                self.status.set(entry.get('status') or 'Prévia parcial • chapa pelas cotas da legenda')
                if detail:
                    self.status.set(detail['caption_detail']['status'])
                self.note(messages.get(index) or ('Ordem das cotas confirmada. Faltam as posições das prateleiras e as peças internas.' if index in verified else entry.get('note')) or 'Ganchos sem cotas. Para detalhar, importe o desenho cotado só deste painel.')
                if index in positions:
                    ox,oy,oz=positions[index]['model']['pieces'][0]['origin_mm']
                    self.status.set('Prateleira posicionada para revisão, sem as demais peças do armário.')
                    self.note(f'Esquerda: {ox:g} mm e frente: {oy:g} mm informados por você. Altura da face inferior: {oz:g} mm conferidos nos cortes. Não usar para fabricação.')
            else:
                self.clear_model()
                self.status.set(entry.get('status') if drawer or entry.get('diagnostic') else 'Prévia ainda não disponível para este móvel.')
                self.note(entry.get('note') or 'Importe uma página ou imagem cotada só deste móvel.')
        menu.bind('<<ComboboxSelected>>',selected)
        self.ai_btn.configure(text='Listar móveis')
        self.status.set('Selecione um móvel. As cotas da página não serão misturadas.')
        self.note('A lista é formada pelas legendas. Só há prévia quando as cotas do item estão claras.')
        self.progress_finish('questions')

        if len(items)==1 and (0 in verified_details or items[0].get('drawer_measurements')
                              or items[0].get('hardware_note') or items[0].get('bookcase_review')
                              or items[0].get('bookcase_unverified') or items[0].get('shaker_shelf_review')
                              or items[0].get('cut_list_unpositioned') or items[0].get('projection_unverified')):
            menu.current(0)
            selected(None)

    def show_round_refinement(self, form):
        self.clear_questions()
        self.show_detail_actions(134)
        known=form['values']; requested=form['pending']
        ttk.Label(self.questions_panel,text='Mesa redonda identificada',style='Section.TLabel').pack(anchor='w')
        n=len(known)
        ttk.Label(self.questions_panel,text=f'O app já tem {n} de 6 cotas. Complete só as indicadas abaixo.',
                  wraplength=385).pack(anchor='w',pady=(2,5))
        self.round_missing_inputs={}
        for k in requested:
            row=ttk.Frame(self.questions_panel)
            row.pack(fill='x',pady=2)
            label=TABLE_FIELDS[k]+(' • cotas incompatíveis' if k in form['conflicts'] else '')
            ttk.Label(row,text=label,wraplength=220).pack(side='left')
            value=tk.StringVar()
            self.round_missing_inputs[k]=value
            entry=ttk.Entry(row,textvariable=value,width=13)
            entry.pack(side='right')
            self.details.bind_wheel(entry)
            entry.bind('<FocusIn>',lambda e,w=entry:self.details.reveal(w))
        def apply():
            if self.busy: return
            values={**{k:format(v,'.12g') for k,v in known.items()},
                    **{k:v.get() for k,v in self.round_missing_inputs.items()}}
            try:
                result=manual_round_table(values,source='Cotas lidas, calculadas e confirmadas')
            except ValueError as e:
                self.error(e); return
            self.analysis_revision+=1
            self.progress_begin(False)
            self.ai_result(result,self.analysis_revision,{})
        self.resume_btn=ttk.Button(self.details_actions,text='Gerar com as cotas confirmadas',command=apply,style='Accent.TButton')
        self.resume_btn.pack(side='left',pady=(4,0))

    def quick_cabinet(self):
        if self.busy: return
        preview=self.preview_meta or {}
        fields={k:v for k,v in preview.get('fields',{}).items() if preview.get('sources',{}).get(k)!='estimada'}
        fields={**self.ai_session.get('dimension_evidence',{}),**fields,**self.ai_session.get('cabinet_answers',{})}
        try:
            values=input_fields({k:v.get() for k,v in self.user_dimensions.items()})
            values.update(collect_replies({q:v.get() for q,v in self.answers.items()})[0])
        except ValueError as exc: return self.error(exc)
        fields.update(values)
        missing=[k for k in ('largura_mm','altura_mm','profundidade_mm') if k not in fields]
        known_features={k:preview[k] for k in ('rear_confirmed','shelf_count') if k in preview}
        self.show_cabinet({'fields':fields,'sources':preview.get('sources',{}),'missing':missing,**known_features},manual=True)
        self.ai_session['manual_fields']=fields
        self.status.set('Confira ou complete as cotas e gere a prévia sem rodar a IA.')
    def show_cabinet(self,meta,manual=False,*,edit=False):
        self.clear_questions(); self.cabinet_mode=manual
        fields,sources=meta.get('fields',{}),meta.get('sources',{})
        pending=set(meta.get('missing',[]))
        if meta.get('unscaled_export_block'):
            pending.update(k for k,v in sources.items() if str(v).startswith('estimada'))
        keys=[k for k in CABINET_FIELDS if manual or edit or k in pending]
        self.show_detail_actions(132 if len(keys)>2 else 104)
        if not keys:
            ttk.Label(self.questions_panel,text='Prévia pronta para conferir',
                      style='Section.TLabel').pack(anchor='w')
            ttk.Label(self.questions_panel,text='Não há cotas obrigatórias pendentes para esta prévia. Confira as estimativas antes de exportar.',
                      wraplength=420).pack(anchor='w',pady=(2,4))
            self.preview_btn=ttk.Button(self.details_actions,text='Editar cotas da prévia',
                                        command=lambda:self.show_cabinet(meta,edit=True))
            self.preview_btn.pack(side='left')
            return
        title='Complete só as cotas indicadas' if pending and not (manual or edit) else 'Edição de cotas do armário'
        ttk.Label(self.questions_panel,text=title,style='Section.TLabel').grid(row=0,column=0,columnspan=2,sticky='w',pady=(0,4))
        first=None
        for i,key in enumerate(keys):
            value=fields.get(key)
            label=CABINET_FIELDS[key].replace(' total, incluindo portas (mm)',' total (mm)')
            if key=='fundo_mm' and meta.get('rear_confirmed'): label='Espessura do fundo (mm)'
            if value is not None: label+=f' • {value:g} {sources.get(key,"")}'
            ttk.Label(self.questions_panel,text=label,wraplength=240).grid(row=i+1,column=0,sticky='w',padx=(0,7),pady=2)
            var=tk.StringVar(); self.cabinet_inputs[key]=var
            entry=ttk.Entry(self.questions_panel,textvariable=var,width=12)
            entry.grid(row=i+1,column=1,sticky='w',pady=2)
            self.details.bind_wheel(entry)
            entry.bind('<FocusIn>',lambda e,w=entry:self.details.reveal(w))
            if first is None: first=entry
        self.resume_btn=ttk.Button(self.details_actions,text='Continuar' if pending and not edit else 'Aplicar cotas à prévia',
                                   command=self.run_ai,style='Accent.TButton')
        self.resume_btn.pack(side='left',pady=(4,0))
        if first is not None: first.focus_set()

    def show_questions(self,questions,*,preview_first=False,offer_cabinet=False,compact_labels=None):
        prior=self.ai_session.get('reply_fields',{})
        self.clear_questions()
        unique=list(dict.fromkeys(q.strip() for q in questions if q.strip()))
        view_requests=[q for q in unique if re.match(r'^(?:envie|adicione|anexe|forneça)\s+(?:(?:a|uma|outra|um|o)\s+)?(?:vista|imagem|referência|foto|pdf|desenho)\b',q,re.I)]
        measures=[q for q in unique if q not in view_requests]
        self.show_detail_actions(154 if compact_labels else (112 if len(unique)<=1 else 140))
        title=('Falta uma referência' if view_requests else 'Falta uma cota') if len(unique)==1 else 'Para completar o modelo'
        ttk.Label(self.questions_panel,text=title,style='Section.TLabel').pack(anchor='w')
        for question in view_requests:
            ttk.Label(self.questions_panel,text=question,wraplength=440).pack(anchor='w',pady=(2,2))
        if view_requests:
            self.preview_btn=ttk.Button(self.details_actions,text='Adicionar imagem ou PDF',command=self.add_requested_views,
                                        style='Accent.TButton' if not measures else 'TButton')
            self.preview_btn.pack(side='left',padx=(0,6))
        if not measures: return
        ttk.Label(self.questions_panel,text='Medidas sem unidade são lidas em mm.').pack(anchor='w',pady=(1,4))
        area=ScrollFrame(self.questions_panel,height=min(136,max(38,len(measures)*36)))
        area.pack(fill='x')
        first=None
        for question in measures:
            line=ttk.Frame(area.body); line.pack(fill='x',pady=(0,3),padx=(0,5))
            line.columnconfigure(0,weight=3); line.columnconfigure(1,weight=2)
            label=ttk.Label(line,text=(compact_labels or {}).get(question,question),wraplength=270)
            label.grid(row=0,column=0,sticky='w',padx=(0,7))
            value=tk.StringVar(value=prior.get(question,'')); self.answers[question]=value
            entry=ttk.Entry(line,textvariable=value,width=14)
            entry.grid(row=0,column=1,sticky='ew')
            entry.bind('<FocusIn>',lambda e,w=line:area.reveal(w))
            for widget in (line,label,entry): area.bind_wheel(widget)
            if first is None: first=entry
        self.resume_btn=ttk.Button(self.details_actions,text='Continuar',command=self.run_ai,style='Accent.TButton')
        self.resume_btn.pack(side='left')
        if first is not None: first.focus_set()

    def run_ai(self):
        if self.busy:return
        try: new_values=input_fields({k:v.get() for k,v in self.cabinet_inputs.items()})
        except ValueError as e: return self.error(e)
        raw={q:v.get().strip() for q,v in self.answers.items() if v.get().strip()}
        try:
            user_dimensions=input_fields({k:v.get() for k,v in self.user_dimensions.items()})
            parsed,reply=collect_replies(raw)
            part_values=answer_updates(raw)
            new_values.update(parsed)
        except ValueError as e: return self.error(e)
        manual=self.cabinet_mode
        instructions=self.instructions.get('1.0','end').strip()
        caption=not manual and caption_route(
            self.im, edited=bool(user_dimensions or new_values or raw or instructions), extra=self.extra_views)
        if self.im is None and not manual:return self.error('Selecione uma imagem ou PDF primeiro.')
        if manual:
            new_values={**self.ai_session.get('manual_fields',{}),**user_dimensions,**new_values}
            if any(k not in new_values for k in ('largura_mm','altura_mm','profundidade_mm')):
                return self.error('Para a prévia de armário, informe largura, altura e profundidade total.')
        elif (not caption and (self.cabinet_inputs or self.answers or self.ai_session.get('questions'))
              and not (new_values or reply or user_dimensions)
              and not (self.ai_session.get('drawer_view_review') is True and (self.extra_views or instructions))):
            return self.error('Preencha ao menos uma resposta ou cota antes de continuar. A análise anterior foi preservada.')
        setup=not(caption or manual or self.cabinet_inputs or self.ai_session.get('part_sources')) and needs_setup()
        if setup and not messagebox.askyesno('Preparação inicial','O Forma3D precisa baixar o motor e o modelo de IA uma única vez (vários GB). Reserve espaço livre e mantenha a internet ligada. Depois disso, a análise funciona offline e as referências ficam neste computador. Iniciar preparação?'): return
        im=self.im.copy() if self.im is not None else None
        text=getattr(self,'text',''); ins=instructions
        session=dict(self.ai_session)
        session['part_answers']={**session.get('part_answers',{}),**part_values}
        if manual and self.preview_meta and not session.get('facts'):
            session['cabinet_base']={k:v for k,v in self.preview_meta.get('fields',{}).items() if self.preview_meta.get('sources',{}).get(k)!='estimada'}
            session['cabinet_base'].update({k:self.preview_meta[k] for k in ('rear_confirmed','shelf_count') if k in self.preview_meta})
            session['cabinet_base_sources']=self.preview_meta.get('sources',{})
        session['reply_fields']={**session.get('reply_fields',{}),**raw}
        saved=dict(session.get('normalized_replies',{}))
        saved.update(zip(raw,reply))
        session['normalized_replies']=saved
        if saved: ins+='\nRespostas confirmadas:\n'+'\n'.join(saved.values())[-3000:]
        values={**session.get('cabinet_answers',{}),**new_values}; session['cabinet_answers']=values
        refs=[(pic.copy(),txt) for pic,txt in self.extra_views]
        revision=self.analysis_revision; self.busy=True; self.set_analysis_buttons(True); self.status.set('Processando localmente'); self.progress_begin(setup)
        # Typed outer dimensions can make an immediate envelope, even while the model is running.
        if not self.parts and not manual and self.im is not None:
            draft=provisional({'visual_volume':{**user_dimensions,**values}},{})
            if draft.get('model'): self.show_visual_draft(draft,revision)
        def job():
            try: data=analyze(im,text,ins,progress=lambda msg:self.after(0,lambda m=msg:self.progress_stage(m,revision)),session=session,cabinet_answers=values,manual_cabinet=manual,extra_views=refs,user_dimensions=user_dimensions,on_preview=lambda draft:self.after(0,lambda d=draft:self.show_visual_draft(d,revision))); self.after(0,lambda:self.ai_result(data,revision,session,manual))
            except Exception as e: msg=str(e); self.after(0,lambda:self.ai_error(msg,revision))
        threading.Thread(target=job,daemon=True).start()
    def set_analysis_buttons(self, busy):
        for button in (self.ai_btn,getattr(self,'resume_btn',None),getattr(self,'preview_btn',None)):
            if button is not None: button.state(['disabled' if busy else '!disabled'])
    def ai_error(self,msg,revision):
        self.busy=False; self.set_analysis_buttons(False)
        if revision!=self.analysis_revision: self.progress_finish('stale'); return
        self.progress_finish('error')
        self.note('A tentativa falhou. A prévia anterior, se houver, foi mantida.\n'+msg)
        self.error('Não foi possível concluir a análise.\n'+msg)
    def show_visual_draft(self,draft,revision):
        if revision!=self.analysis_revision or not isinstance(draft,dict): return
        if not self.parts or self.visual_draft is not None or self.preview_meta is not None:
            if (self.visual_draft or {}).get('kind') in ('partial','measured_parts') and draft.get('kind') in ('reference','envelope','diagram'):
                return
            self.visual_draft=draft
            self.preview_meta=None; self.confirm.set(False)
            if draft.get('model'):
                if draft['model'].get('review_kind')=='positioned_shelf':
                    from positioned_shelf_review import geometry
                    self.spec,self.parts=geometry(draft)
                else:
                    self.spec,self.parts,_,_=parse_geometry(draft['model'])
            else:
                self.spec=None; self.parts=[]
            self.render()
    def ai_result(self,data,revision,session,manual=False):
        self.busy=False; self.set_analysis_buttons(False)
        if revision!=self.analysis_revision: self.progress_finish('stale'); return
        try:
            spec,parts,questions,warnings=parse_geometry(data)
            self.reference_focus(data.get('reference_focus') if questions else None)
            previous_questions=self.ai_session.get('questions') or []
            self.ai_session=session
            if table:=data.get('coded_table'):
                self.show_coded_table_unit(table,revision)
                return
            if evidence:=data.get('outline_anchors'):
                self.show_outline_unit(evidence,revision)
                return
            if items:=data.get('pdf_caption_items'):
                self.show_pdf_caption_items(items,revision)
                return
            meta=data.get('cabinet_preview')
            if round_form:=data.get('round_table_form'):
                self.show_round_refinement(round_form)
                self.progress_finish('questions')
                self.status.set('Mesa redonda reconhecida. Complete apenas as cotas indicadas.')
                self.note('Sem chute: cotas não lidas ou em conflito precisam de confirmação.')
                return
            if questions:
                if data.get('projection_review'):
                    self.confirm.set(False)
                    self.show_questions(questions,offer_cabinet=False)
                    self.ai_btn.configure(text='Continuar com a espessura confirmada')
                    self.status.set('Montagem sem chute: falta confirmar a espessura.')
                    self.note('\n'.join(warnings))
                    self.progress_finish('questions')
                    return
                if data.get('light_panel_review'):
                    self.confirm.set(False)
                    self.show_questions(questions,offer_cabinet=False,compact_labels=LIGHT_PANEL_LABELS)
                    self.ai_btn.configure(text='Continuar com as cotas digitadas')
                    self.status.set('Modo leve: confira as três cotas antes de gerar a prévia.')
                    self.note('\n'.join(warnings))
                    self.progress_finish('questions')
                    return
                if data.get('visual_draft'): self.show_visual_draft(data['visual_draft'],revision)
                if data.get('caption_refinement'):
                    detail=data.get('caption_detail', {})
                    self.clear_questions()
                    self.show_detail_actions(130)
                    ttk.Label(self.questions_panel,text=detail.get('heading','Cotas da chapa lidas; ganchos sem cotas'),
                              style='Section.TLabel').pack(anchor='w')
                    self.preview_btn=ttk.Button(self.details_actions,text=detail.get('button','Adicionar vista cotada dos ganchos'),
                                                command=self.add_requested_views,style='Accent.TButton')
                    self.preview_btn.pack(anchor='w',pady=(4,0))
                    if reference_box(data.get('visual_draft')):
                        ttk.Button(self.details_actions,text='Salvar volume de referência (.skp)',
                                   command=self.export_reference_volume).pack(anchor='w',pady=(4,0))
                    self.ai_btn.configure(text='Gerar 3D')
                    self.status.set(detail.get('status','Prévia da chapa disponível. Falta cotar os ganchos.'))
                    self.progress_finish('questions')
                    self.note('\n'.join(questions+warnings))
                    return
                if data.get('shape_refinement') in ('measure','view'):
                    if data['shape_refinement']=='measure':
                        self.show_questions(questions,offer_cabinet=False)
                        self.ai_btn.configure(text='Continuar com a cota')
                        self.status.set('Informe só a medida indicada para conferir o contorno.')
                    else:
                        self.clear_questions()
                        self.show_detail_actions(118)
                        ttk.Label(self.questions_panel,text='O contorno ainda não foi confirmado',
                                  style='Section.TLabel').pack(anchor='w')
                        self.preview_btn=ttk.Button(self.details_actions,text='Adicionar vista superior cotada',
                                                    command=self.add_requested_views,style='Accent.TButton')
                        self.preview_btn.pack(side='left',pady=(4,0))
                        self.ai_btn.configure(text='Gerar 3D')
                        self.status.set('Cotas externas lidas. O desenho ainda não confirma a forma em 3D.')
                    self.progress_finish('questions')
                    self.note('\n'.join(warnings))
                    return
                if meta is not None: self.show_cabinet(meta,manual)
                elif session.get('round_outline') and (self.visual_draft or {}).get('kind')=='envelope':
                    self.clear_questions()
                    self.show_detail_actions(118)
                    ttk.Label(self.questions_panel,text='Mesa redonda: volume externo lido',
                              style='Section.TLabel').pack(anchor='w')
                    self.preview_btn=ttk.Button(self.details_actions,text='Adicionar vista cotada da base',
                                                command=self.add_requested_views,style='Accent.TButton')
                    self.preview_btn.pack(side='left',pady=(4,0))
                elif session.get('part_sources'): self.show_questions(questions,offer_cabinet=False)
                else: self.show_questions(questions)
                self.ai_btn.configure(text='Continuar com as respostas')
                self.progress_finish('questions')
                if self.parts and meta is None and not session.get('reply_fields'):
                    self.note('A prévia continua visível. Informe apenas o que o desenho não confirmou.')
                else: self.note('Informações necessárias:\n'+'\n'.join(questions+warnings))
                if session.get('part_sources'):
                    self.note('As partes dimensionadas já estão visíveis.\n'+'\n'.join(warnings))
                    self.status.set('Complete só as medidas indicadas para refinar a prévia.')
                elif previous_questions and set(questions)<=set(previous_questions) and meta is None:
                    self.status.set('Ainda não foi possível confirmar os pontos indicados. Confira a referência ou as respostas.')
                elif self.parts and meta is None and not session.get('reply_fields'):
                    self.status.set('Prévia 3D disponível. As perguntas não bloqueiam a visualização.')
                    self.progress_detail.set('A prévia não substitui as informações pedidas abaixo.')
                else: self.status.set('Responda abaixo da prévia. O trabalho anterior foi preservado.')
                return
            if (draft:=data.get('visual_draft')) and draft.get('kind')=='measured_parts':
                self.clear_questions(); self.show_visual_draft(draft,revision)
                self.ai_btn.configure(text='Gerar prévia novamente')
                self.note('Prévia de peças medidas. Não é um projeto de fabricação.\n'+'\n'.join(warnings))
                self.status.set(f'{len(parts)} peças prontas • confira o modelo antes de exportar.')
                self.progress_finish('success')
                return
            if draft and draft.get('kind')=='estimated':
                self.visual_draft=draft;self.preview_meta=None;self.spec=spec;self.parts=parts;self.confirm.set(False)
                if draft.get('shape_needs_reference') is True:
                    self.show_questions(['Adicione um desenho cotado das peças ou um corte que mostre o interior.'])
                    self.ai_btn.configure(text='Gerar 3D')
                    self.render(); self.progress_finish('questions')
                    self.progress_title.set('Forma e peças não confirmadas')
                    self.note('Não é necessário repetir as cotas externas já informadas.\n'+'\n'.join(warnings))
                    self.status.set('Apenas prévia: falta uma referência que comprove a forma e as peças.')
                    return
                if data.get('shape_refinement') in ('measure','view'):
                    if data['shape_refinement']=='measure':
                        self.show_questions(questions,offer_cabinet=False)
                        self.ai_btn.configure(text='Continuar com a cota')
                        self.status.set('Informe só a medida indicada para conferir o contorno.')
                    else:
                        self.clear_questions()
                        self.show_detail_actions(118)
                        ttk.Label(self.questions_panel,text='O contorno ainda não foi confirmado',
                                  style='Section.TLabel').pack(anchor='w')
                        self.preview_btn=ttk.Button(self.details_actions,text='Adicionar vista superior cotada',
                                                    command=self.add_requested_views,style='Accent.TButton')
                        self.preview_btn.pack(side='left',pady=(4,0))
                        self.ai_btn.configure(text='Gerar 3D')
                        self.status.set('Cotas externas lidas. O desenho ainda não confirma a forma em 3D.')
                    self.progress_finish('questions')
                    self.note('\n'.join(warnings))
                    return
                if meta is not None: self.show_cabinet(meta,manual)
                else:
                    questions=[label for key,label in CABINET_FIELDS.items()
                               if key in ('largura_mm','altura_mm','profundidade_mm') and any(label in w and 'estimada' in w for w in warnings)]
                    self.show_questions(questions or ['Adicione um desenho com as cotas externas explícitas.'])
                self.render();self.progress_finish('success')
                self.progress_title.set('Prévia com medidas estimadas')
                self.note('Confira as cotas estimadas antes da exportação.\n'+'\n'.join(warnings))
                self.status.set('Prévia: confirme as medidas estimadas para continuar.')
                return
            if meta is not None:
                self.visual_draft=None; self.preview_meta=meta; self.spec=spec; self.parts=parts; self.confirm.set(False)
                self.show_cabinet(meta,manual); self.render(); self.progress_finish('success')
                self.progress_title.set('Prévia do armário pronta')
                self.ai_btn.configure(text='Gerar novamente')
                self.note('PRÉVIA • não usar para fabricação.\n'+'\n'.join(warnings))
                self.status.set(f'{len(parts)} peças • {spec.largura*10:g} × {spec.altura*10:g} × {spec.profundidade*10:g} mm')
                return
            self.clear_questions(); self.preview_meta=None; self.visual_draft=None
            self.ai_btn.configure(text='Gerar 3D'); self.ai_session={}; self.spec=spec; self.parts=parts; self.confirm.set(False); self.render(); self.progress_finish('success')
            overlaps=[]
            for i,p in enumerate(parts):
                for q in parts[i+1:]:
                    if all(min(p.xyz[k]+p.size[k],q.xyz[k]+q.size[k])-max(p.xyz[k],q.xyz[k])>0.01 for k in range(3)): overlaps.append(p.name+' / '+q.name)
            self.note('Modelo gerado automaticamente. Confira as cotas e a geometria.\n'+'\n'.join(warnings)+('\nPossíveis interferências (caixas envolventes): '+', '.join(overlaps[:10]) if overlaps else ''))
            self.status.set(f'{len(parts)} peças • {spec.largura:g} × {spec.altura:g} × {spec.profundidade:g} cm')
        except Exception as e: self.progress_finish('error'); self.clear_model(); self.error(e)
    def read_spec(self):
        data={k:v.get() for k,v in self.vars.items()}
        for k in ('largura','altura','profundidade','espessura'): data[k]=float(data[k].replace(',','.'))
        for k in ('prateleiras','colunas','gavetas','portas'): data[k]=int(data[k])
        return Spec(**data,fundo=self.fundo.get())
    def generate(self):
        if self.busy: return self.error('Aguarde a análise atual.')
        self.analysis_revision+=1; self.ai_session={}; self.clear_questions(); self.clear_model()
        try:
            s=self.read_spec(); p=build(s); self.spec=s; self.parts=p; self.render(); self.status.set(f'{len(p)} peças • {s.largura:g} × {s.altura:g} × {s.profundidade:g} cm'); return True
        except Exception as e: self.error(e); return False
    def render(self):
        c=self.canvas;c.delete('all'); w=c.winfo_width();h=c.winfo_height()
        if not self.parts:
            if self.im is not None and w>35 and h>65:
                ref=self.im.copy(); ref.thumbnail((w-25,h-52)); self.reference_preview=ImageTk.PhotoImage(ref)
                c.create_image(w/2,h/2+14,image=self.reference_preview)
                label='REFERÊNCIA 2D • faltam cotas para montar o volume 3D' if self.visual_draft else 'REFERÊNCIA 2D • aguardando análise'
                c.create_text(12,12,anchor='nw',text=label,fill='#33465c',font=('Segoe UI',10,'bold'))
            else: c.create_text(w/2,h/2,text='Importe uma imagem ou PDF',fill='#62758b',font=('Segoe UI',14))
            return
        sh=shapes(self.parts,self.yaw,self.pitch,self.hide.get())
        side=max(4,min(24,int(w*.035)))
        bottom=max(3,min(11,h//12))
        top=max(5,min(33,h//4))
        tr=fit(sh,side,bottom,max(1,w-2*side),max(1,h-top-bottom))
        for _,poly,col in sh:
            pts=[v for q in poly for v in (tr(*q)[0],h-tr(*q)[1])]; c.create_polygon(pts,fill='#%02x%02x%02x'%col,outline='#65707a',width=1)
        draft_label={'envelope':'VOLUME EXTERNO • geometria ainda não modelada','partial':'RASCUNHO PARCIAL • geometria não conferida','measured_parts':'PRÉVIA DE PEÇAS • não usar para fabricação','diagram':'VOLUME EXTERNO • confira os eixos lidos no desenho','estimated':'PRÉVIA • contém medidas estimadas'}.get((self.visual_draft or {}).get('kind'))
        if (self.visual_draft or {}).get('shape_needs_reference') is True:
            draft_label='PRÉVIA • forma e peças não confirmadas'
        if draft_label:
            c.create_text(12,12,anchor='nw',text=draft_label,fill='#995a18',font=('Segoe UI',10,'bold'))
            return
        c.create_text(12,12,anchor='nw',text=f'{('PRÉVIA' if self.preview_meta else self.spec.tipo.upper())}   {self.spec.largura:g} × {self.spec.altura:g} × {self.spec.profundidade:g} cm',fill='#33465c')
    def drag_start(self,e):self.last=(e.x,e.y)
    def drag(self,e):
        if self.last:self.yaw+=(e.x-self.last[0])*.012; self.pitch=max(-1.5,min(1.5,self.pitch+(e.y-self.last[1])*.008));self.last=(e.x,e.y);self.render()
    def view(self,y,p):self.yaw=y;self.pitch=p;self.render()
    def save_project(self):
        if getattr(self,'ai_session',{}).get('raster_ai_pending') is True:
            return self.error('Confirme as cotas pedidas antes de salvar o modelo.')
        measured=bool(self.visual_draft and self.visual_draft.get('kind')=='measured_parts')
        if self.visual_draft and not measured: return self.error('Finalize as cotas e peças antes de salvar como projeto. Esta prévia é só visual.')
        try:
            s=self.spec if self.spec is not None else self.read_spec(); data=geometry_json(s,self.parts) if s.tipo=='personalizado' else asdict(s); f=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('Projeto Forma3D','*.json')])
            if self.preview_meta: data['cabinet_preview']=self.preview_meta
            if measured:
                data['review_only']=True
                measured_model=self.visual_draft.get('model',{})
                data['warnings']=measured_model.get('warnings',[])
                # Preserve only diagnostic lineage. It never authorizes a
                # technical export and carries no source path or filename.
                trace=measured_model.get('projection_trace')
                if isinstance(trace,dict) and trace.get('format')=='three_view_coordinates_mm_v1':
                    data['projection_trace']=trace
                trace=measured_model.get('drawer_trace')
                if isinstance(trace,dict) and trace.get('format')=='drawer_rabbet_review_v1':
                    data['drawer_trace']=trace
            if f: Path(f).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8');self.status.set('Projeto salvo')
        except Exception as e:self.error(e)
    def clear_project_reference(self):
        # Project JSON stores geometry and lineage, not the previous session's drawing.
        self.path=self.im=self.thumb=self.reference_preview=None
        self.text=''
        self.reference_revision+=1
        self.page.set('1')
        self.extra_views.clear()
        self.views_status.set('Frente, lateral e superior • mesmo móvel')
        for value in self.user_dimensions.values(): value.set('')
        self.instructions.delete('1.0','end')
        self.ref.delete('all')
        self.ref.create_text(160,56,text='Referência não incluída no projeto',fill='#607085')
        if self.reference_options.winfo_manager(): self.toggle_reference_options()
        self.hide.set(False)
        self.yaw,self.pitch,self.last=.65,.38,None
        self.progress_finish('stale')
        self.ai_btn.configure(text='Gerar 3D')

    def open_project(self):
        if self.busy: return self.error('Aguarde a análise atual antes de abrir outro projeto.')
        f=filedialog.askopenfilename(filetypes=[('Projeto Forma3D','*.json')])
        if not f:return
        try:
            data=json.loads(Path(f).read_text(encoding='utf8'))
            if 'pieces' in data:
                spec,parts,questions,warnings=parse_geometry(data)
                if questions: raise ValueError('Projeto incompleto.')
                preview_meta=data.get('cabinet_preview') if isinstance(data.get('cabinet_preview'),dict) else None
                review_only=data.get('review_only') is True
                self.clear_project_reference()
                self.analysis_revision+=1; self.ai_session={}; self.visual_draft=None; self.clear_questions()
                self.preview_meta=preview_meta
                if review_only:
                    self.visual_draft={'kind':'measured_parts','model':data}
                self.spec=spec;self.parts=parts;self.confirm.set(False);self.render()
                if self.preview_meta: self.show_cabinet(self.preview_meta,manual=True)
                note=(('PRÉVIA • não usar para fabricação.\n'+'\n'.join(warnings))
                      if self.preview_meta or review_only else 'Projeto de peças individuais aberto.')
                interference=door_interference_message(parts)
                self.note(note+('\n\n'+interference if interference else ''))
                self.status.set(f'Projeto aberto • {len(parts)} peça(s)'
                                +(' • somente para revisão' if self.preview_meta or review_only else '')
                                +(' • sobreposição de portas' if interference else ''))
                return
            s=Spec(**data); parts=build(s)
            self.clear_project_reference()
            self.analysis_revision+=1; self.ai_session={}; self.clear_questions()
            self.visual_draft=self.preview_meta=None
            for k,v in self.vars.items():v.set(str(getattr(s,k)))
            self.fundo.set(s.fundo);self.confirm.set(False)
            self.spec,self.parts=s,parts
            self.render()
            self.note('Projeto paramétrico aberto. Confira as cotas antes de exportar.')
            self.status.set(f'Projeto aberto • {len(parts)} peça(s)')
        except Exception as e:self.error(e)
    def export_reference_volume(self):
        if self.busy: return self.error('A análise ainda está em andamento.')
        if getattr(self,'ai_session',{}).get('raster_ai_pending') is True:
            return self.error('Confirme as cotas pedidas antes de salvar o volume.')
        draft=self.visual_draft
        if not reference_box(draft):
            return self.error('Não há volume disponível com as três cotas externas confirmadas no PDF.')
        blank=draft.get('native_reference_volume')=='chapa'
        title='Salvar chapa para revisão' if blank else 'Salvar volume de referência'
        warning=('O SKP contém a chapa externa sem furos, usinagem ou montagem. Não serve para fabricação. Salvar mesmo assim?'
                 if blank else 'O SKP terá só uma caixa com as cotas externas confirmadas. Não inclui recortes, peças internas ou ferragens e não serve para fabricação. Salvar mesmo assim?')
        if not messagebox.askyesno(title, warning):
            return
        folder=filedialog.askdirectory(title='Pasta do SKP de referência')
        if not folder: return
        try:
            path=write_reference_skp(draft,Path(folder))
        except (OSError, ValueError, RuntimeError) as exc:
            return self.error(exc)
        messagebox.showinfo('Volume de referência',f'SKP salvo: {path.name}\nNão usar para fabricação.')

    def export(self):
        if self.busy: return self.error('A análise ainda está em andamento.')
        if getattr(self,'ai_session',{}).get('raster_ai_pending') is True:
            return self.error('Confirme as cotas pedidas antes de exportar.')
        measured=bool(self.visual_draft and self.visual_draft.get('kind')=='measured_parts')
        if self.visual_draft and not measured: return self.error('A prévia parcial não pode ser exportada como modelo técnico.')
        if self.parts and (interference:=door_interference_message(self.parts)):
            return self.error('Exportação bloqueada. '+interference)
        if self.preview_meta or measured:
            if self.format.get() not in ('SKP moderno','SKP legado','PDF vistas','DXF faces'):
                return self.error('Prévia: exporte apenas SKP, DXF faces ou PDF para revisão. Não é uma lista de fabricação.')
            pending=bool(self.preview_meta and self.preview_meta.get('back_status')=='pending')
            notice='O painel traseiro ainda não foi confirmado e não aparece no arquivo.\n\n' if pending else ''
            if not messagebox.askyesno('Exportar prévia',notice+'O arquivo é apenas para conferência visual, não para fabricação. Exportar a prévia?'): return
        elif not self.confirm.get(): return self.error('Confirme as medidas e hipóteses antes de exportar.')
        if not self.parts or self.spec is None: return self.error('Gere um modelo antes de exportar.')
        folder=filedialog.askdirectory(title='Pasta de saída')
        if not folder:return
        spec,parts=self.spec,self.parts
        root=Path(folder)
        base='Forma3D_PREVIA' if self.preview_meta or measured else 'Forma3D_'+spec.tipo
        fmt=self.format.get()
        tasks={
            'SKP moderno': ('.skp',lambda path:skp(spec,parts,path)),
            'SKP legado': ('_legado.skp',lambda path:skp(spec,parts,path,False)),
            'DXF faces': ('_faces.dxf',lambda path:dxf(spec,parts,path,faces=True)),
            'DXF 3D': ('_3D.dxf',lambda path:dxf(spec,parts,path)),
            'DXF 2D': ('_2D.dxf',lambda path:dxf(spec,parts,path,True)),
            'STL': ('.stl',lambda path:stl(parts,path)),
            'PDF vistas': ('.pdf',lambda path:pdf(spec,parts,path,path.stem,review_only=bool(measured or self.preview_meta))),
            'CSV peças': ('_pecas.csv',lambda path:cutlist(parts,path)),
        }
        all_suffixes=[suffix for suffix,_ in tasks.values()]
        if spec.tipo=='personalizado' and any(part.shape=='cylinder' for part in parts):
            if fmt=='DXF 2D': return self.error('DXF 2D de cilindros ainda não suportado. Use DXF faces ou PDF vistas.')
            tasks.pop('DXF 2D')
        if any(part.shape=='profile' for part in parts):
            if fmt=='CSV peças': return self.error('O CSV não representa recortes de contorno. Use DXF 2D ou SKP.')
            tasks.pop('CSV peças')
        if fmt!='Pacote completo' and fmt not in tasks:
            return self.error('Selecione um formato disponível para este modelo.')
        selected=[k for k in tasks if k!='SKP legado'] if fmt=='Pacote completo' else [fmt]
        try: stem=free_stem(root,base,all_suffixes)
        except OSError as exc: return self.error(exc)
        done=[];errors=[]
        for k in selected:
            suffix,writer=tasks[k]
            target=root/(stem+suffix)
            try: write_new_file(target,writer); done.append(target.name)
            except FileExistsError: errors.append(f'{k}: {target.name} já existe e foi preservado. Exporte novamente.')
            except Exception as exc: errors.append(f'{k}: {exc}')
        if not done:
            return self.error('Nenhum arquivo exportado.\n'+'\n'.join(errors))
        self.status.set(f'Exportação: {len(done)} arquivo(s) salvo(s)')
        body='Arquivos gerados:\n'+'\n'.join(done)+'\n\nPasta: '+str(root)
        if errors: body+='\n\nFalhas:\n'+'\n'.join(errors)
        messagebox.showinfo('Exportação',body)
def main(argv=None):
    import sys
    from offline_diagnostic import OPTION, run
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] == OPTION:
        return run(args[1:])
    App().mainloop()
    return 0


if __name__=='__main__':
    raise SystemExit(main())












