"""Evidence rules for a single flat rectangular sheet, never a cabinet."""
import re
from cabinet import input_fields
from labelled_dimensions import normalized, VALUE
from part_recovery import box, data_for

TITLE = re.compile(r'^(?:painel\s*[-:–]\s*uma chapa retangular|painel retangular unico|chapa retangular unica)\.?$')
COMPLEX = re.compile(r'\b(?:recortes?|furos?|chanfros?|chanfrad\w*|curv\w*|dobrad\w*|puxadores?|cavidades?|pe[cç]as|chapas|modulos?|numera[cç][aã]o)\b')
LABELED = {
    'largura_mm': r'largura(?: total)?',
    'profundidade_mm': r'(?:profundidade(?: total)?|comprimento)',
    'altura_mm': r'espessura(?: (?:da chapa|do painel))?',
}
Q = 'Qual é a profundidade da chapa retangular, em mm?'

def lines_for(raw):
    rows = [line.strip(' •*') for line in normalized(raw[:5000]).splitlines()]
    coord = re.compile(r'^\d{1,4},\d{1,4}:\s+\S')
    header = lambda line: line.startswith('posicoes de cotas (') and line.endswith(':')
    end = next((i for i,line in enumerate(rows) if header(line) or coord.match(line)),len(rows))
    tail = rows[end+1:] if end<len(rows) and header(rows[end]) else rows[end:]
    if any(line and not coord.match(line) for line in tail):
        return []  # unexpected text after coordinates: do not hide a view or cota
    return [line for line in rows[:end] if line]

def eligible(rows):
    return sum(bool(TITLE.fullmatch(line)) for line in rows)==1 and not any(COMPLEX.search(line) for line in rows)

def mm(key, value):
    return input_fields({key:value})[key]

def matching(rows, key, pattern):
    values=set()
    for line in rows:
        match=re.fullmatch(pattern,line)
        if match:
            try: values.add(mm(key,match[1]))
            except ValueError: return set()
    return values

def explicit(raw):
    rows=lines_for(raw)
    if not eligible(rows): return {}
    dims={}
    for key,label in LABELED.items():
        seen=matching(rows,key,rf'{label}\s*[:=–-]\s*({VALUE})\.?')
        if len(seen)!=1: return {}
        dims[key]=seen.pop()
    return dims

def weak_axes(raw, observation):
    """For the two-view unlabelled layout, only retain corroborated width and thickness."""
    rows=lines_for(raw)
    if not eligible(rows):return {}
    if any(re.match(r'(?:profundidade|espessura|largura)\b',line) for line in rows):
        return {}  # Incomplete or conflicting explicit labels are not unlabeled dimensions.
    top=[i for i,line in enumerate(rows) if line=='vista superior']
    front=[i for i,line in enumerate(rows) if line=='vista frontal']
    if len(top)!=1 or len(front)!=1 or not top[0]<front[0] or front[0]!=len(rows)-1:return {}
    title=next(i for i,line in enumerate(rows) if TITLE.fullmatch(line))
    if not title<top[0]:return {}
    width=matching(rows[title+1:top[0]],'largura_mm',rf'({VALUE})')
    thickness=matching(rows[top[0]+1:front[0]],'altura_mm',rf'({VALUE})')
    if len(width)!=1 or len(thickness)!=1:return {}
    w,t=width.pop(),thickness.pop()
    geometric=observation.get('visual_volume')
    board=observation.get('cabinet')
    if not isinstance(geometric,dict) or not isinstance(board,dict) or board.get('kind')!='other':return {}
    if geometric.get('largura_mm')!=w or geometric.get('profundidade_mm') is not None or board.get('chapa_mm')!=t:return {}
    if not 1<=t<=100 or w<=2*t:return {}
    return {'largura_mm':w,'altura_mm':t}

def model(dims):
    w,d,t=(dims.get(key) for key in ('largura_mm','profundidade_mm','altura_mm'))
    if not all(isinstance(n,(int,float)) and not isinstance(n,bool) and 1<=n<=15000 for n in (w,d,t)):
        return None
    if t>100 or min(w,d)<=2*t: return None
    result=data_for([box('Chapa retangular',(0,0,0),(w,d,t))],['Apenas a chapa retangular de referência; sem ferragens ou usinagem.'])
    return {**result,'visual_draft':{'kind':'measured_parts','model':result}}
