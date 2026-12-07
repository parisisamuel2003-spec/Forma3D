"""Explicit external reference boxes for catalog shelves and cabinet sections."""
import re

from caption_panel import _ANY_TUPLE, _FACT, _PAIR, _SEP, _mm
from labelled_dimensions import normalized
from visual_draft import provisional

_TITLE=re.compile(r'^(?:\d{1,2}[.) –-]?\s+)?(estantes?|armarios?|roupeiros?)\s*:')
_TRIPLE=re.compile(rf'{_PAIR}{_SEP}{_FACT}')
_ORDER=re.compile(r'\s*\(\s*([lap])\s*x?\s*([lap])\s*x?\s*([lap])\s*\)')
_UNSAFE=re.compile(r'\b(?:alternativ\w*|ou|aproximad\w*|exempl\w*|embalage\w*|inter[nm][ao]s?|variavel)\b')
_AXES={'l':'largura_mm','a':'altura_mm','p':'profundidade_mm'}
_NEXT='Para modelar as peças, importe a vista frontal e o corte cotados do item. Não foram inferidos encaixes, portas ou alturas das prateleiras.'


def draft(source, ordered, order, scope=None):
    if source not in ('estante','armario') or len(order)!=3 or set(order)!=set('lap'):
        return None
    vals=dict(zip(order,ordered))
    if len(ordered)!=3 or not all(0<v<=15000 for v in ordered):
        return None
    preview=provisional({'visual_volume':{_AXES[k]:v for k,v in vals.items()}},{})
    if not preview.get('model'):
        return None
    preview.update(kind='partial',native_reference_volume=source)
    if source=='estante' and scope in ('unidade','conjunto'):
        preview['reference_scope']=scope
    return preview


def inspect(text, known, conflicts, focus):
    s=normalized(text)
    title=_TITLE.match(s)
    if not title or conflicts or _UNSAFE.search(s):
        return []
    found=list(_ANY_TUPLE.finditer(s))
    if not 1<=len(found)<=8 or s[title.end():found[0].start()].strip():
        return []
    source='estante' if title[1].startswith('estante') else 'armario'
    if source=='estante' and len(found)!=1:
        return []
    if any(s[left.end():right.start()].strip()!='/' for left,right in zip(found,found[1:])):
        return []
    end=found[-1].end()
    order_match=_ORDER.match(s[end:])
    order=''.join(order_match.groups()) if order_match else ''
    if order and set(order)!=set('lap'):
        return []
    if not order and (source!='estante' or len(found)!=1 or s[end:].lstrip().startswith('(')):
        return []
    triples=[_TRIPLE.fullmatch(x[0]) for x in found]
    if any(t is None for t in triples):
        return []
    groups=[t.groups() for t in triples]
    if not groups[-1][-1]:
        return []
    units={u for g in groups for u in g[1::2] if u}
    if len(units)>1 and any(not g[-1] for g in groups):
        return []
    values=[]
    for g in groups:
        default=g[-1] or groups[-1][-1]
        row=tuple(_mm(g[i],g[i+1] or default) for i in (0,2,4))
        if not all(0<v<=15000 for v in row):
            return []
        values.append(row)
        if order and any(k==_AXES[axis] and abs(row[i]-v)>.01
                         for i,axis in enumerate(order) for k,v in known.items()):
            return []
    if known and not order:
        return []
    entries=[]
    needs_scope=title[1]=='estantes'
    for i,v in enumerate(values,1):
        pretty='Estante' if source=='estante' else 'Armário'
        label=pretty+(f' · trecho cotado {i} de {len(values)}' if len(values)>1 else '')
        msg=_NEXT if order else 'A legenda tem três medidas, mas não informa a ordem dos eixos.'
        if len(values)>1:
            msg='Use este volume separadamente: a ordem de montagem e a posição dos trechos não foram confirmadas. '+msg
        if needs_scope:
            msg += ' Confirme se a medida é de uma estante ou do conjunto.'
        evidence=None if needs_scope else draft(source,v,order)
        if len(values)>1 and evidence:
            evidence['reference_section']=i
        entries.append({'label':label,'focus':focus,'draft':evidence,
             'status':'Volume externo de referência. Detalhes internos pendentes.',
             'note':msg, 'axis_order_mm':v if needs_scope or not order else None,
             'axis_order':order,'scope_required':needs_scope})
    return entries
