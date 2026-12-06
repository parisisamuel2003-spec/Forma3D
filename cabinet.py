"""Deterministic, non-production preview for rectangular cabinets, in millimetres."""
import math, re
import unicodedata
from engine import parse_geometry
from technical_base import compute

FIELDS = {
    'largura_mm': 'Largura total (mm)',
    'altura_mm': 'Altura total (mm)',
    'profundidade_mm': 'Profundidade total, incluindo portas (mm)',
    'chapa_mm': 'Espessura da caixa (mm)',
    'porta_mm': 'Espessura das portas (mm)',
    'folga_mm': 'Folga entre portas (mm)',
    'portas': 'Quantidade de portas (0 se não houver)',
    'tampo_mm': 'Espessura do tampo (mm)',
    'fundo_mm': 'Fundo (mm; 0 se não houver)',
}
REQUIRED = ('largura_mm', 'altura_mm', 'profundidade_mm')
LIMITS = {**{k: (1, 15000) for k in REQUIRED}, 'chapa_mm': (3, 100), 'porta_mm': (3, 100),
          'folga_mm': (0, 25), 'portas': (0, 30), 'tampo_mm': (3, 100), 'fundo_mm': (0, 100)}
RULES = {'chapa_mm': 18.0, 'porta_mm': 18.0, 'folga_mm': 2.0}
# Preview rules are local product defaults, not manufacturing recommendations.
ALIASES = {'largura_total':'largura_mm', 'largura_total_mm':'largura_mm',
           'altura_total':'altura_mm', 'altura_total_mm':'altura_mm',
           'profundidade_total':'profundidade_mm', 'profundidade_total_mm':'profundidade_mm',
           'espessura_caixa':'chapa_mm', 'espessura_porta':'porta_mm', 'folga_entre_portas':'folga_mm',
           'espessura_fundo':'fundo_mm', 'painel_traseiro_mm':'fundo_mm'}

def number(key, value):
    if value is None: return None
    low, high = LIMITS[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f'{FIELDS[key]}: informe um valor entre {low} e {high}.')
    if key == 'fundo_mm' and 0 < value < 1:
        raise ValueError('Informe pelo menos 1 mm para o fundo, ou 0 se não houver.')
    if key == 'portas' and value != int(value):
        raise ValueError('Quantidade de portas precisa ser inteira.')
    return int(value) if key == 'portas' else float(value)

def input_fields(texts):
    """Parse only the fields actually answered; do not confirm placeholders."""
    result = {}
    for key, raw in texts.items():
        if key not in FIELDS: continue
        raw = raw.strip().lower()
        if not raw: continue
        match = re.fullmatch(r'([+-]?(?:[0-9]+(?:[.,][0-9]+)?|[.,][0-9]+))\s*(mm|cm|m)?',raw)
        if not match or (key == 'portas' and match[2]):
            raise ValueError(f'{FIELDS[key]}: use um número' + ('.' if key == 'portas' else ', opcionalmente seguido de mm, cm ou m.'))
        value = float(match[1].replace(',', '.')) * {None:1,'mm':1,'cm':10,'m':1000}[match[2]]
        result[key] = number(key, value)
    return result

def question_field(question):
    exact={label:key for key,label in FIELDS.items()}
    if question in exact: return exact[question]
    q=''.join(c for c in unicodedata.normalize('NFKD',question.casefold()) if not unicodedata.combining(c))
    if 'espessura' in q:
        if re.search(r'\b(fundo|painel traseiro)\b',q): return 'fundo_mm'
        front=re.search(r'\b(portas?|frentes?)\b',q)
        box=re.search(r'\b(caixa|laterais?|estrutura)\b',q)
        if front and not box: return 'porta_mm'
        if box and not front: return 'chapa_mm'
    if 'folga' in q and re.search(r'\bentre (?:as )?portas\b',q): return 'folga_mm'
    return None

def collect_replies(replies):
    values={}; details=[]
    for q,raw in replies.items():
        if not raw.strip(): continue
        key=question_field(q)
        if key:
            value=input_fields({key:raw})[key]
            if key in values and abs(values[key]-value)>1e-6:
                raise ValueError(f'{FIELDS[key]}: há respostas diferentes para a mesma medida.')
            values[key]=value
            details.append(f'{q}: {value:g}'+(' mm' if key!='portas' else ''))
        else:
            details.append(f'{q}: {raw.strip()}')
    return values,details


def preview(facts, known, overrides=None, *, manual=False, source_tiers=None, blocked=()):
    info = facts.get('cabinet')
    if manual: info = {'kind': 'rectangular'}
    if not isinstance(info,dict) or info.get('kind') != 'rectangular' or info.get('complex') is True:
        return None
    values, sources, unresolved = {}, {}, set()
    for key in FIELDS:
        raw = []
        if info.get(key) is not None: raw.append((info[key], 'lida'))
        for k,v in known.items():
            if ALIASES.get(k,k)==key:
                raw.append((v, (source_tiers or {}).get(k, 'lida')))
        try: valid = [(number(key, v), origin) for v,origin in raw]
        except ValueError: valid=[]; unresolved.add(key)
        if valid:
            if max(v for v,_ in valid)-min(v for v,_ in valid) > (0 if key in ('portas','fundo_mm') else .5):
                unresolved.add(key)
            else:
                values[key],sources[key] = valid[0]
    unresolved.update(ALIASES.get(key,key) for key in blocked)
    for key,value in (overrides or {}).items():
        if key not in FIELDS: continue
        values[key]=number(key,value);sources[key]='informada';unresolved.discard(key)
    base={'unit':'mm','questions':[],'warnings':[],'overall_mm':[],'pieces':[]}
    missing=[k for k in REQUIRED if k not in values or k in unresolved]
    meta={'fields':dict(values),'sources':sources,'missing':missing,'preview_only':True,
          'omitted':['Ferragens, puxadores e divisões internas não foram modelados.']}
    back=values.get('fundo_mm') if 'fundo_mm' not in unresolved else None
    meta['back_status']='pending' if back is None else ('absent' if back==0 else 'modeled')
    rear_confirmed=known.get('rear_confirmed') is True
    shelf_count=known.get('shelf_count')
    if rear_confirmed and back is None and 'fundo_mm' not in unresolved:
        meta['rear_confirmed']=True
    if type(shelf_count) is int and 0<=shelf_count<=30:
        meta['shelf_count']=shelf_count
    base['cabinet_preview']=meta
    if missing:
        base['questions']=[FIELDS[k]+(' • cotas conflitantes' if k in unresolved else '') for k in missing]
        return base
    w,h,d=(values[k] for k in REQUIRED)
    count=values.get('portas') if 'portas' not in unresolved else None
    if count is None: meta['omitted'].append('Portas omitidas: quantidade não confirmada.')
    needs=('chapa_mm','porta_mm','folga_mm') if count else ('chapa_mm',)
    for key in needs:
        if key not in values or key in unresolved:
            values[key]=RULES[key];sources[key]='estimada'
    t=values['chapa_mm']; pt=values['porta_mm'] if count else 0
    g=values['folga_mm'] if count and count>1 else 0
    full_top='tampo_mm' in values and 'tampo_mm' not in unresolved
    top=values['tampo_mm'] if full_top else t
    body_d=d-pt
    issues=[]
    if back is not None and back>=body_d:
        issues.append('O fundo deve ser mais fino que a profundidade interna da caixa.')
    if w<=2*t or h<=t+top or body_d<=t:
        issues.append('Dimensões incompatíveis com a espessura da caixa ou das portas.')
    if count and w<=(count-1)*g:
        issues.append('As folgas ocupam toda a largura do móvel.')
    if issues:
        base['questions']=issues;meta['missing']=list(REQUIRED)+list(needs)
        return base
    pieces=[]
    def add(name, xyz, size): pieces.append({'name':name,'shape':'box','origin_mm':xyz,'size_mm':size})
    add('Lateral esquerda',(0,pt,0),(t,body_d,h-top if full_top else h))
    add('Lateral direita',(w-t,pt,0),(t,body_d,h-top if full_top else h))
    add('Base',(t,pt,0),(w-2*t,body_d,t))
    add('Tampo',(0 if full_top else t,0 if full_top else pt,h-top),(w if full_top else w-2*t,d if full_top else body_d,top))
    if back:
        add('Fundo',(t,d-back,t),(w-2*t,back,h-t-top))
    elif back is None:
        if meta.get('rear_confirmed'):
            meta['omitted'].append('A referência indica traseira fechada. Informe apenas a espessura do painel traseiro.')
        elif 'fundo_mm' in unresolved:
            meta['omitted'].append('As referências discordam sobre o fundo. Informe a espessura ou 0 se não houver.')
        else:
            meta['omitted'].append('Fundo a confirmar: informe a espessura ou digite 0 se o móvel não tiver fundo.')
    if shelf_count:
        noun='prateleira' if shelf_count==1 else 'prateleiras'
        meta['omitted'].append(f'Referência informa {shelf_count} {noun}. Opcionais nesta prévia: não foram inventadas posições nem medidas.')
    if count:
        leaf=compute('porta_igual',[w,0,0,g,count])
        for i in range(count): add(f'Porta {i+1}',(i*(leaf+g),0,0),(leaf,pt,h-top if full_top else h))
    meta['fields']=dict(values)
    base.update(overall_mm=[w,d,h],pieces=pieces)
    base['warnings']=[('Sem fundo' if k=='fundo_mm' and v==0 else f'{FIELDS[k]}: {v:g}')+f' ({sources[k]})' for k,v in values.items()]
    base['warnings'].extend(meta['omitted'])
    parse_geometry(base)
    return base
