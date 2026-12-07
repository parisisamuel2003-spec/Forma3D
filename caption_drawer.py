"""Preview only the annotated outer volume of an individually captioned drawer cabinet."""
import re

from caption_panel import _ANY_TUPLE, _PAIR, _FACT, _SEP, _mm
from labelled_dimensions import normalized
import drawer_details
import drawer_view_links

_TITLE = re.compile(r'(?m)^[ \t]*(?:[0-9]{1,2}(?:[.)–-][ \t]*|[ \t]+))?gaveteiro\b')
_ORDER = re.compile(r'\s*\(\s*(l)\s*(?:[x×]\s*)?([ap])\s*(?:[x×]\s*)?([ap])\s*\)')
_TRIPLE = re.compile(rf'{_PAIR}{_SEP}{_FACT}')
_COUNT = re.compile(r'(?<![\w.,+-])([0-9]{1,2})\s+gavetas?\b')
_COUNT_RANGE = re.compile(r'\b[0-9]{1,2}\s*(?:a|ou|/|–|-)\s*[0-9]{1,2}\s+gavetas?\b')
_OTHER = re.compile(
    r'\b(?:embalage(?:m|ns)|exempl\w*|aproximad\w*|alternativ\w*|'
    r'armarios?|estantes?|bancadas?|curv\w*|recort\w*|vazad\w*|modulos?|'
    r'profundidade interna|largura interna|altura interna)\b'
)
_AXES = {'l': 'largura_mm', 'a': 'altura_mm', 'p': 'profundidade_mm'}
_QUESTION = 'Envie uma vista frontal e um corte cotados das frentes e das divisões das gavetas.'


def _number(v):
    return f'{v:g}'.replace('.', ',')


def preview(text, known=None, conflicts=()):
    """Return the preview and verified axes, never pieces ready to export."""
    caption, views = drawer_details.split_caption(text)
    s = normalized(caption)
    if len(_TITLE.findall(s)) != 1 or _OTHER.search(s) or conflicts:
        return None
    tuples = list(_ANY_TUPLE.finditer(s))
    if len(tuples) != 1:
        return None
    span = tuples[0]
    triple = _TRIPLE.fullmatch(span[0])
    order = _ORDER.match(s[span.end():])
    if not (triple and order) or set(order.groups()) != set(_AXES):
        return None
    raw = triple.groups()
    if not raw[-1]:  # only a trailing shared unit is inherited
        return None
    dims = {_AXES[key]: _mm(raw[i*2], raw[i*2+1] or raw[-1]) for i, key in enumerate(order.groups())}
    if not all(0 < v <= 15000 for v in dims.values()):
        return None
    if any(key in dims and abs(dims[key]-v) > .01 for key,v in (known or {}).items()):
        return None
    w,h,d = (dims[_AXES[key]] for key in 'lap')
    counts = {int(match) for match in _COUNT.findall(s) if int(match) > 0}
    count = next(iter(counts)) if len(counts)==1 and not _COUNT_RANGE.search(s) else None
    count_label = f"{count} {'gaveta' if count==1 else 'gavetas'}" if count else ''
    label = 'Gaveteiro' + (f' • {count_label}' if count_label else '') + f' • {_number(w)} mm de largura'
    size = ' × '.join(_number(v) for v in (w,h,d))
    summary = f'Cotas externas: {size} mm (largura × altura × profundidade).'
    if count:
        summary += f' A legenda indica {count_label}, sem cotar as divisões.'
    note = 'Para detalhar, importe uma vista frontal e um corte cotados só deste gaveteiro.'
    body = {'unit':'mm','overall_mm':[w,d,h],'questions':[],'warnings':[],
            'pieces':[{'name':'Volume externo do gaveteiro','shape':'box',
                       'origin_mm':[0,0,0],'size_mm':[w,d,h]}]}
    result = {'unit':'mm','overall_mm':[],'pieces':[],'questions':[_QUESTION],
              'warnings':[summary, 'A prévia não inclui gavetas, divisões nem ferragens.'],
              'visual_draft':{'kind':'partial','model':body,'native_reference_volume':'gaveteiro'},
              'caption_refinement':True,
              'caption_detail':{'label':label, 'heading':'Cotas externas do gaveteiro lidas',
                                'button':'Adicionar vistas cotadas do gaveteiro',
                                'status':'Prévia externa do gaveteiro. Faltam as divisões.',
                                'note':summary+' '+note}}
    if item_id:=drawer_view_links.reference(caption):
        result['caption_link']={'id':item_id,'source':text}
    if views:
        pieces,problem=drawer_details.parts(views,(w,d,h),count)
        detail=result['caption_detail']
        if pieces:
            confirmed=sum(p['name'].startswith('Frente ') for p in pieces)
            dividers=len(pieces)-confirmed
            per_piece=f'Peças conferidas: {confirmed} frente(s), {dividers} divisória(s).'
            summary=summary.replace(', sem cotar as divisões.','.')
            if count and confirmed<count:
                per_piece+=f' Falta cotar {count-confirmed} frente(s).'
            result['visual_draft'].pop('native_reference_volume',None)
            result['visual_draft']['model']=drawer_details.model(pieces)
            result['caption_verified_views']=True
            result['warnings']=[summary,per_piece]
            result['questions']=[drawer_details.NEXT]
            detail.update(heading='Frentes e divisórias cotadas',status='Prévia parcial das peças cotadas.',
                          note=' '.join((summary,per_piece,drawer_details.NEXT)))
        else:
            result['questions']=[problem]
            detail['note']=summary+' '+problem
    return result,dims
