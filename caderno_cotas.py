"""Reproducible synthetic notebook for Forma3D caption comprehension."""
import argparse
from collections import Counter
import json
from math import isfinite
from pathlib import Path
import re
from time import perf_counter

CLASSES = ('painel','estante','gaveteiro')
AXES = ('largura','altura','profundidade')
COUNT_NAME = {'painel':'ganchos','estante':'prateleiras','gaveteiro':'gavetas'}
LABEL = {'painel':'Painel','estante':'Estante','gaveteiro':'Gaveteiro'}

# Items per page: type and distinct challenge. Geometry is generated below from
# explicit prototype indices (no reuse of example items in the evaluation set).
CASES = (
    (('painel','limpo'),), (('estante','limpo'),), (('gaveteiro','limpo'),),
    (('painel','sem_profundidade'),), (('gaveteiro','sem_ordem'),),
    (('estante','conflito_altura'),), (('gaveteiro','limpo'),('painel','sem_profundidade')),
    (('estante','unidades'),),
    (('painel','unidades'),), (('gaveteiro','unidades'),), (('estante','sem_contagem'),),
    (('gaveteiro','sem_ordem'),), (('painel','conflito_altura'),), (('estante','limpo'),),
    (('gaveteiro','limpo'),('gaveteiro','limpo')), (('painel','sem_profundidade'),('estante','limpo')),
    (('gaveteiro','conflito_altura'),), (('estante','sem_profundidade'),),
    (('painel','limpo'),('gaveteiro','sem_contagem')), (('estante','unidades'),('painel','unidades')),
)


def _quantity(kind,i):
    return (3+i%6) if kind!='estante' else (2+i%4)


def _item(kind, challenge, i):
    dims = {'largura':775+23*i, 'altura':525+19*i,
            'profundidade':(16+i%11 if kind=='painel' else 315+7*i)}
    field = COUNT_NAME[kind]
    qty = _quantity(kind,i)
    answer = {**dims,field:qty}
    heading=f"{LABEL[kind]}"+(f" com {qty} {field}" if challenge!='sem_contagem' else '')
    if challenge=='sem_contagem':
        answer[field]=None
    w,h,d=(dims[k] for k in AXES)
    unit_text=lambda n: f'{n/10:.1f}'.replace('.',',')+' cm'
    if kind=='painel':
        listing=(f'{unit_text(w)} x {h} mm (LA)' if challenge=='unidades' else f'{w} x {h} mm (LA)')
        material='' if challenge=='sem_profundidade' else f'MDF de {d} mm'
        parts=[heading,listing,material]
    elif challenge=='sem_profundidade':
        parts=[heading,f'Largura: {w} mm',f'Altura: {h} mm']
    elif challenge=='sem_ordem':
        # These numbers are not explicitly assigned to axes. Layout is schematic.
        parts=[heading,f'{w} x {h} x {d} mm']
        answer.update(dict.fromkeys(AXES))
    elif challenge=='unidades':
        parts=[heading,f'{d} mm x {unit_text(w)} x {h} mm (PLA)'] if kind=='estante' else [
            heading,f'{unit_text(w)} x {d} mm x {h} mm (LPA)']
    else:
        parts=[heading,f'{w} x {h} x {d} mm (LAP)']
    if challenge=='sem_profundidade':
        answer['profundidade']=None
    if challenge=='conflito_altura':
        parts.append(f'Altura: {h+43} mm')
        answer['altura']=None
    block=[k for k,v in answer.items() if v is None and k in AXES]
    return {'kind':kind,'challenge':challenge,'labels':[x for x in parts if x],
            'fields':answer,'ask':block,'qty':qty}


def _draw_shape(page, fitz, left, right, top, bottom, item):
    # A schematic thumbnail; only explicit cotas establish dimensions.
    p=fitz.Point
    c=(.18,.31,.42)
    ink=(.93,.96,.98)
    box=fitz.Rect(left,top,right,bottom)
    page.draw_rect(box,color=c,fill=ink,width=1.2)
    typ=item['kind']
    if item['challenge']=='sem_contagem':
        return
    if typ=='painel':
        for k in range(item['qty']):
            page.draw_circle(p(left+(right-left)*(k+1)/(item['qty']+1),top+0.5*(bottom-top)),3,color=c)
    else:
        for k in range(1,item['qty']+(typ=='estante')):
            y=top+(bottom-top)*k/(item['qty']+(typ=='estante'))
            page.draw_line(p(left+5,y),p(right-5,y),color=c,width=.7)
        if typ=='gaveteiro':
            for k in range(item['qty']):
                y=top+(bottom-top)*(k+.5)/item['qty']
                x=(left+right)/2
                page.draw_line(p(x-10,y),p(x+10,y),color=c,width=1.2)


def _write_json(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def generate(root):
    import fitz
    root.mkdir(parents=True,exist_ok=False)
    examples=root/'exemplos'
    review=root/'avaliacao'
    examples.mkdir()
    review.mkdir()
    gold={'exemplos':{},'avaliacao':{}}
    for page_id,case in enumerate(CASES,1):
        split='exemplos' if page_id<=8 else 'avaliacao'
        name=f'{page_id:02}.pdf'
        path=root/split/name
        answers={}
        with fitz.open() as doc:
            page=doc.new_page(width=780,height=540)
            page.insert_text((42,48),f'FORMA3D | AMOSTRA FICTICIA {page_id:02}', fontsize=15,color=(.16,.25,.34))
            page.insert_text((42,369),'Vistas esquematicas, sem escala. Considere as cotas escritas.',fontsize=9,color=(.3,.35,.4))
            for j,(kind,challenge) in enumerate(case):
                ident='único' if len(case)==1 else ('esquerda','direita')[j]
                item=_item(kind,challenge,page_id*2+j)
                left=48 if len(case)==1 else (42 if j==0 else 445)
                x2=left+(228 if len(case)>1 else 244)
                y0=105+(page_id%3*8)
                _draw_shape(page,fitz,left,x2,y0,245,item)
                page.insert_text((left,287),'\n'.join(item['labels']),fontsize=10)
                answers[ident]={'kind':kind,'fields':item['fields'],'ask':item['ask'],'desafio':challenge}
            doc.save(path)
        gold[split][name]=answers
    _write_json(examples/'gabarito-exemplos.json',gold['exemplos'])
    _write_json(root/'gabarito-reservado.json',gold['avaliacao'])
    return gold


def score(gold,predictions):
    totals=Counter()
    per={}
    for page,items in gold.items():
        stats=Counter()
        actual=predictions.get(page,{})
        for key,wanted in items.items():
            proposed=actual.get(key,{})
            f=proposed.get('fields',{})
            asked=set(proposed.get('ask',[]))
            stats['itens']+=1
            stats['itens_corretos']+=int(proposed.get('kind')==wanted['kind'])
            for label,value in wanted['fields'].items():
                got=f.get(label)
                stats['campos_com_gabarito']+=int(value is not None)
                stats['campos_sem_cota']+=int(value is None)
                numeric=isinstance(got,(int,float)) and not isinstance(got,bool) and isfinite(got)
                if value is None:
                    stats['chutes']+=int(got is not None)
                elif got is None:
                    stats['omitidos']+=1
                elif numeric and abs(got-value)<=0.05:
                    stats['certos']+=1
                else:
                    stats['errados']+=1
            stats['chutes']+=sum(v is not None for k,v in f.items() if k not in wanted['fields'])
            target=set(wanted['ask'])
            stats['perguntas_esperadas']+=len(target)
            stats['perguntas_certas']+=len(asked & target)
            stats['perguntas_extras']+=len(asked-target)
        stats['itens_inventados']+=len(set(actual)-set(items))
        totals.update(stats)
        per[page]=dict(stats)
    totals['paginas_fora_da_avaliacao']=len(set(predictions)-set(gold))
    return {'total':dict(totals),'por_arquivo':per}


def _kind(label):
    txt=label.casefold()
    return next((k for k in CLASSES if re.search(r'\b'+k+r'\b',txt)),None)


def _draft_answer(label,draft):
    kind=_kind(label)
    f={}
    if draft and kind in ('painel','gaveteiro'):
        v=draft.get('model',{}).get('overall_mm',[])
        if len(v)==3:
            for k,value in zip(('largura','profundidade','altura'),v):
                f[k]=value
        if kind=='gaveteiro' and (m:=re.search(r'\b([0-9]+) gavetas?\b',label.casefold())):
            f['gavetas']=int(m[1])
    return {'kind':kind,'fields':f,'ask':[]}


def baseline(root):
    from unittest.mock import patch
    from vision import analyze,load_reference
    folder=root/'avaliacao'
    out={}
    times=[]
    # This is only the currently integrated, deterministic native PDF route.
    # Do not trigger fallback OCR or Qwen on the 8 GB notebook.
    with patch('vision._chat',side_effect=AssertionError('Qwen must not run')), \
         patch('vision.cached_reference_ocr',side_effect=AssertionError('OCR must not run')):
        for path in sorted(folder.glob('*.pdf')):
            start=perf_counter()
            image,txt,_=load_reference(path)
            d={}
            if 'forma3d_catalog_items' in image.info:
                r=analyze(image,txt,'')
                for item in r['pdf_caption_items']:
                    ident='esquerda' if item['focus'][0]<0.5 else 'direita'
                    d[ident]=_draft_answer(item['label'],item['draft'])
            elif 'forma3d_caption_ready' in image.info:
                r=analyze(image,txt,'')
                which=r.get('caption_detail',{}).get('label','Painel')
                d['único']=_draft_answer(which,r.get('visual_draft'))
            out[path.name]=d
            times.append(perf_counter()-start)
    return out,round(sum(times),3)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--generate',action='store_true')
    group=p.add_mutually_exclusive_group()
    group.add_argument('--baseline',action='store_true')
    group.add_argument('--predictions',type=Path,help='JSON no formato dos gabaritos')
    a=p.parse_args()
    if a.generate:
        gold=generate(a.root)
        print(f"Exemplos: {len(gold['exemplos'])}; avaliacao: {len(gold['avaliacao'])}")
    if a.baseline or a.predictions:
        expected=json.loads((a.root/'gabarito-reservado.json').read_text(encoding='utf-8'))
        if a.baseline:
            predictions,seconds=baseline(a.root)
            _write_json(a.root/'previsoes-sem-ia.json',predictions)
        else:
            predictions=json.loads(a.predictions.read_text(encoding='utf-8'))
            seconds=None
        report=score(expected,predictions)
        report['segundos_no_preparo_e_leitura']=seconds
        dest=a.root/('placar-sem-ia.json' if a.baseline else 'placar-'+a.predictions.stem+'.json')
        _write_json(dest,report)
        print(json.dumps(report['total'],ensure_ascii=True))
        print('Seconds:',seconds)


if __name__=='__main__':
    main()
