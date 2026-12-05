"""Local technical library browser for Tkinter."""
import tkinter as tk
from tkinter import ttk
import webbrowser
from technical_base import ENTRIES, VERSION, CALCS, search, field_names, compute

def show_technical_library(parent):
    existing=getattr(parent,'_technical_window',None)
    if existing is not None and existing.winfo_exists():
        existing.lift(); existing.focus_force();return
    win=tk.Toplevel(parent);parent._technical_window=win
    win.title('Forma3D | Base técnica');win.geometry('850x610');win.minsize(650,500);win.transient(parent)
    root=ttk.Frame(win,padding=14);root.pack(fill='both',expand=True)
    ttk.Label(root,text='Base técnica de mobiliário',font=('Segoe UI',18,'bold')).pack(anchor='w')
    ttk.Label(root,text=f'{len(ENTRIES)} regras e referências • Ed. {VERSION} • consulta offline').pack(anchor='w',pady=(2,8))
    bar=ttk.Frame(root);bar.pack(fill='x',pady=(0,8))
    query=tk.StringVar();category=tk.StringVar(value='Todas')
    ttk.Label(bar,text='Buscar').pack(side='left',padx=(0,5));entry=ttk.Entry(bar,textvariable=query)
    entry.pack(side='left',fill='x',expand=True)
    options=['Todas']+sorted({e.category for e in ENTRIES})
    ttk.Combobox(bar,textvariable=category,values=options,state='readonly',width=18).pack(side='left',padx=(6,0))
    main=ttk.Panedwindow(root,orient='horizontal');main.pack(fill='both',expand=True)
    first=ttk.Frame(main);second=ttk.Frame(main,padding=(9,0,0,0));main.add(first,weight=1);main.add(second,weight=2)
    scroll=ttk.Scrollbar(first,orient='vertical');scroll.pack(side='right',fill='y')
    results=tk.Listbox(first,height=10,exportselection=False,yscrollcommand=scroll.set,font=('Segoe UI',10))
    results.pack(fill='both',expand=True);scroll.config(command=results.yview)
    title=tk.StringVar();brief=tk.StringVar();source=tk.StringVar();feedback=tk.StringVar()
    ttk.Label(second,textvariable=title,font=('Segoe UI',12,'bold'),wraplength=395).pack(anchor='w')
    ttk.Label(second,textvariable=brief,wraplength=395,justify='left').pack(anchor='w',pady=(6,3))
    ttk.Label(second,textvariable=source,wraplength=395,justify='left').pack(anchor='w',pady=(3,3))
    act=ttk.Frame(second);act.pack(fill='x')
    btn=ttk.Button(act,text='Abrir fonte oficial');btn.pack(side='left')
    calc=ttk.Frame(second);calc.pack(fill='x',pady=(8,3))
    ttk.Label(second,textvariable=feedback,wraplength=390,justify='left').pack(anchor='w')
    matches=[]
    def show(_=None):
        selected=results.curselection()
        for child in calc.winfo_children(): child.destroy()
        feedback.set('')
        if not selected:
            title.set('Nenhum resultado');brief.set('Tente um termo como vão, MDF ou MOVENTO.');source.set('');btn.state(['disabled']);return
        item=matches[selected[0]];title.set(item.title)
        brief.set(f'{item.description}\n\nQuando vale: {item.scope}')
        source.set('Fonte: '+item.source)
        btn.configure(command=lambda:url_open(item.url))
        btn.state(['!disabled'] if item.url else ['disabled'])
        if item.key not in CALCS:return
        ttk.Label(calc,text='Calcular • medidas em mm').grid(row=0,column=0,columnspan=2,sticky='w',pady=(0,3))
        fields=[]
        for i,label in enumerate(field_names(item.key),1):
            var=tk.StringVar();fields.append(var)
            ttk.Label(calc,text=label,wraplength=215).grid(row=i,column=0,sticky='w',padx=(0,6))
            ttk.Entry(calc,textvariable=var,width=10).grid(row=i,column=1,sticky='w')
        product=tk.StringVar()
        if item.key.startswith('movento_'):
            ttk.Label(calc,text='Modelo de corrediça confirmado').grid(row=6,column=0,sticky='w')
            ttk.Combobox(calc,textvariable=product,values=('760H','766H'),state='readonly',width=8).grid(row=6,column=1,sticky='w')
        def calculate():
            try: values=[float(v.get().strip().replace(',','.')) for v in fields]
            except ValueError: feedback.set('Preencha todos os valores. Use 0 só quando o desconto for realmente zero.');return
            try: out=compute(item.key,values,product.get())
            except ValueError as e: feedback.set(str(e));return
            feedback.set(f'Resultado: {out:.3f}'.rstrip('0').rstrip('.')+' mm. Confira as condições acima.')
        ttk.Button(calc,text='Calcular',command=calculate).grid(row=8,column=0,columnspan=2,sticky='w',pady=(5,1))
    def url_open(url):
        if url.startswith('https://'): webbrowser.open(url)
    def refresh(*_):
        matches[:]=search(query.get(),None if category.get()=='Todas' else category.get())
        results.delete(0,'end')
        for item in matches: results.insert('end',item.title)
        if matches: results.selection_set(0)
        show()
    query.trace_add('write',refresh);category.trace_add('write',refresh)
    results.bind('<<ListboxSelect>>',show);refresh();entry.focus_set()
