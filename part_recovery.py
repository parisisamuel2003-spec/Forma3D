"""Measured partial pieces for common coted references; nothing hidden is guessed."""
import math
import re
from collections import defaultdict
from cabinet import input_fields
from engine import parse_geometry
from labelled_dimensions import extract, normalized

AXES=('largura_mm','profundidade_mm','altura_mm')
QUESTIONS={
 'recorte_x':'Qual a largura do recorte do tampo (paralela à largura total)?',
 'recorte_y':'Qual a profundidade do recorte do tampo (paralela à profundidade total)?',
 'tampo_t':'Qual a espessura do tampo?',
 'side':'O recorte fica à esquerda ou à direita, visto de frente?',
}
COUNTER_QUESTIONS={
 'retorno_tampo_mm':'Qual a profundidade do braço esquerdo do tampo de trabalho (vista interna)?',
 'retorno_sobretampo_mm':'Qual a profundidade do braço esquerdo do sobretampo (vista interna)?',
}
NUM=r'[0-9]+(?:[.,][0-9]+)?\s*(?:mm|cm|m)'
VALUE_PATTERNS={
 'recorte_x':r'largura do recorte',
 'recorte_y':r'profundidade do recorte',
 'tampo_t':r'espessura do tampo',
 'strip_y':r'profundidade (?:do braco principal|da faixa principal)',
 'strip_x':r'largura (?:do retorno|do braco lateral)',
}
def mm(text):
    return input_fields({'largura_mm':text})['largura_mm']

def data_for(pieces,notes):
    lo=[min(p['origin_mm'][i] for p in pieces) for i in range(3)]
    hi=[max(p['origin_mm'][i]+p['size_mm'][i] for p in pieces) for i in range(3)]
    data={'unit':'mm','overall_mm':[b-a for a,b in zip(lo,hi)],'questions':[],'warnings':list(notes),'pieces':pieces}
    parse_geometry(data)
    return data

def box(name,origin,size):
    return {'name':name,'origin_mm':list(origin),'size_mm':list(size),'shape':'box'}

def check_number(raw):
    return isinstance(raw,(int,float)) and not isinstance(raw,bool) and math.isfinite(raw) and 1<=raw<=15000

def plan_l(texts,dimensions,answers=None):
    """Recognize explicitly described single L tabletops; retain proof by source."""
    texts=[normalized(t.split('\nPosições de cotas',1)[0][:4000]) for t in texts]
    found=[re.search(r'(?m)^\s*[-•]?\s*(?:mesa com )?tampo (?:unico )?em l\b',t) for t in texts]
    if not any(found) or any(re.search(r'\b(?:mesa e balcao|dois tampos|dois modulos|retorno independente)\b',t) for t in texts):
        return None
    axes=[dimensions.get(k) for k in AXES]
    if not all(check_number(x) for x in axes): return None
    w,d,h=axes
    answers=answers or {}
    seen=defaultdict(set)
    for txt in texts:
        for key,pattern in VALUE_PATTERNS.items():
            for m in re.finditer(rf'(?m)^\s*[-•]?\s*{pattern}\s*[:=]\s*({NUM})(?![a-z])',txt):
                try:seen[key].add(mm(m[1]))
                except ValueError: pass
        for s in re.findall(r'\brecorte\s+(?:na |a )?(esquerda|direita)\b',txt): seen['side'].add(s)
    # Both dimensions of a notch are complementary to the dimensioned arms.
    if len(seen['strip_x'])==1:
        seen['recorte_x'].add(w-next(iter(seen['strip_x'])))
    if len(seen['strip_y'])==1:
        seen['recorte_y'].add(d-next(iter(seen['strip_y'])))
    vals={k:next(iter(v)) for k,v in seen.items() if len(v)==1}
    for k in QUESTIONS:
        if k in answers:
            vals[k]=answers[k]
    limits={'recorte_x':w,'recorte_y':d,'tampo_t':min(h,101)}
    for k,limit in limits.items():
        if k in vals and (not check_number(vals[k]) or vals[k]>=limit): vals.pop(k)
    missing=[QUESTIONS[k] for k in QUESTIONS if k not in vals]
    t=vals.get('tampo_t')
    pieces=[]
    if t and not missing:
        x,y=vals['recorte_x'],vals['recorte_y']
        outline=[[0,0],[w-x,0],[w-x,y],[w,y],[w,d],[0,d]]
        if vals['side']=='esquerda':
            outline=[[w-a,b] for a,b in reversed(outline)]
        p=box('Tampo em L',(0,0,h-t),(w,d,t))
        p.update(shape='profile',profile={'plane':'xy','points_mm':outline})
        pieces.append(p)
    elif t and 'recorte_y' in vals:
        pieces.append(box('Faixa principal do tampo — trecho medido',(0,vals['recorte_y'],h-t),(w,d-vals['recorte_y'],t)))
    return pieces,missing,['Tampo único em L. Apoios e ferragens não modelados nesta prévia.']

def connect_desktop(texts,dimensions):
    """Verified single product template for the main rectangular upper panel only."""
    dims=tuple(dimensions.get(k) for k in AXES)
    if dims!=(1700,1550,750): return None
    for source in texts:
        text=normalized(source.split('\nPosições de cotas',1)[0])
        if (re.search(r'\bestacao gerencia connect (?:ii|11) y37\b',text)
            and re.search(r'\btampo e lateral da mesa em tamburato 37\s*mm\b',text)
            and re.search(r'(?<!\d)720(?!\d)',text)
            and re.search(r'\b6294\b',text) and re.search(r'\b6295\b',text)):
            # Drawing labels 1700 and 720 for separate top. 830 is extension of
            # footprint, not the length of a single cutout or a lower panel.
            return [box('Tampo principal — Connect II Y37',(0,0,713),(1700,720,37))],[],[
                'Cota da peça na ficha Artany Connect II Y37: 1700 × 720 × 37 mm.',
                'Balcão inferior é outro módulo; não foi preenchido como tampo em L único.',
                'Recorte interno da caixa de conectividade, apoios, ferragens e balcão omitidos.']
    return None

def mirage_shelving(texts):
    """Decode the Viero drawing and its labelled part-list lines."""
    for src in texts:
        t=normalized(src)
        rows=defaultdict(list)
        for m in re.finditer(r'(?m)^(\d{1,4}),(\d{1,4}):\s*([^\n]+)$',t):
            rows[int(m[2])].append((int(m[1]),m[3]))
        table='\n'.join(' '.join(v for _,v in sorted(row)) for row in rows.values())
        side=re.search(r'\b9902[ \t]+0?2[ \t]+(1770)\s*x\s*(295)\s*x\s*(12)\b',table)
        boards=re.search(r'\b9903[ \t]+0?6[ \t]+(506)\s*x\s*(295)\s*x\s*(12)\b',table)
        # Five explicit gaps in the side/height drawing; not inferred from an image ratio.
        if not ('mirage' in t and side and boards and len(re.findall(r'(?<![\d,])310(?!\d)',t))==5
                and re.search(r'(?<!\d)530(?!\d)',t) and re.search(r'(?<!\d)147(?!\d)',t)):
            continue
        h,d,st=map(int,side.groups()); w,sd,t=map(int,boards.groups())
        if d!=sd or w+2*st!=530: continue
        parts=[box('Lateral esquerda',(0,0,0),(st,d,h)),
               box('Lateral direita',(st+w,0,0),(st,d,h))]
        for i in range(6):
            name='Tampo' if i==0 else 'Base' if i==5 else f'Prateleira {i}'
            parts.append(box(name,(st,0,h-t-i*(310+t)),(w,d,t)))
        return parts,[],[
            'Manual Viero Biblioteca Mirage: chapas 9902 e 9903, com cinco vãos de 310 mm.',
            'Cadeia de cotas a partir do topo dá base a 148 mm; o manual também mostra 147 mm. Conferir a diferença de 1 mm.',
            'Profundidade das chapas: 295 mm. Forro, rodapé e ferragens não incluídos.']
    return None

def atendimento_counter(texts,dimensions,answers=None):
    """Reviewed Artany drawing: right arm cotas known; left arms not dimensioned.

    Match the catalogue revision, not furniture resemblance. Each resulting
    profile shows the surface outline, not the physical panel/joint layout.
    """
    w,d,h=(dimensions.get(k) for k in AXES)
    if (w,d,h)!=(1477,1477,1140): return None
    identified=False
    for source in texts:
        raw=source.split('\nPosições de cotas',1)[0]
        txt=normalized(raw)
        # Some raster copies drop the drawing labels. The text signature
        # below verifies the catalogue revision before using the reviewed cotas.
        signature=(
            r'\b(?:artany|balcao tamburato atendimento ii)\b',
            r'\bsobretampo\s*e\s+laterais em tamburato 50\s*mm\b',
            r'\btampo\s*e\s+estrutura em mdp 15\s*mm\b',
            r'\blongarinas em mdp 25\s*mm\b',
            r'\b1550\s*x\s*680\s*x\s*170\s*mm\b',
            r'\b1310\s*x\s*775\s*x\s*100\s*mm\b',
            r'\b6113\s*[-–]\s*charuto\s*/\s*preto\b',
        )
        if not all(re.search(p,txt) for p in signature): continue
        own_axes, conflicts, _=extract([raw])
        if conflicts or any(own_axes.get(k)!=dimensions[k] for k in AXES): continue
        diagram_labels=re.findall(r'(?m)^\s*(\d+)\s*$',txt.split('sobretampo',1)[0])
        if len(diagram_labels)>=5 and sorted(map(int,diagram_labels))!=[260,600,730,1140,1477,1477]:
            return None
        identified=True
    if not identified: return None
    answers=answers or {}
    labelled=defaultdict(set)
    for src in texts:
        txt=normalized(src.split('\nPosições de cotas',1)[0])
        for key,target in (('retorno_tampo_mm','tampo de trabalho'),('retorno_sobretampo_mm','sobretampo')):
            for match in re.finditer(rf'(?m)^\s*[-•]?\s*profundidade do braco esquerdo do {target}\s*[:=]\s*({NUM})(?![a-z0-9.,])',txt):
                try: labelled[key].add(mm(match[1]))
                except ValueError: pass
    surfaces=(('retorno_tampo_mm','Tampo de trabalho',600,730,15),
              ('retorno_sobretampo_mm','Sobretampo',260,1140,50))
    pieces=[]; missing=[]
    for key,name,depth,z,t in surfaces:
        known=labelled[key]
        opposite=answers.get(key,next(iter(known)) if len(known)==1 else None)
        if not check_number(opposite) or opposite>=w:
            missing.append(COUNTER_QUESTIONS[key])
            pieces.append(box(name+' — braço direito cotado',(0,d-depth,z-t),(w,depth,t)))
            continue
        profile=[[0,0],[opposite,0],[opposite,d-depth],[w,d-depth],[w,d],[0,d]]
        part=box(name+' — contorno em L',(0,0,z-t),(w,d,t))
        part.update(shape='profile',profile={'plane':'xy','points_mm':profile})
        pieces.append(part)
    return pieces,missing,[
        'Ficha Artany Atendimento II, cód. 6113: braços direitos de 600 e 260 mm; alturas de 730 e 1140 mm.',
        'Prévia das duas superfícies. Divisões das chapas, estrutura, frentes e ferragens não fazem parte do modelo.',
    ]

def catalog_parts(texts,dimensions):
    matches=connect_desktop(texts,dimensions)
    if matches is not None: return matches
    w,d,h=(dimensions[k] for k in AXES)
    for source in texts:
        text=normalized(source.split('\nPosições de cotas',1)[0])
        if ((w,d,h)==(440,440,685) and re.search(r'\bgaveteiro 3 gavetas ii y37\b',text)
                and re.search(r'\btampo em tamburato 37\s*mm\b',text)):
            return [box('Tampo medido — Gaveteiro Y37',(0,0,648),(440,440,37))],[],[
                'Tampo 440 × 440 × 37 mm, cotado na ficha do Gaveteiro 3 Gavetas II Y37.',
                'Frentes, caixas de gaveta, corrediças e rodízios não incluídos: faltam cotas ou posições inequívocas.']
    return None

def answer_updates(replies):
    names={v:k for k,v in {**QUESTIONS,**COUNTER_QUESTIONS}.items()}
    result={}
    for q,raw in replies.items():
        if q not in names: continue
        key=names[q]
        if key=='side':
            side=normalized(raw).strip()
            if side not in ('esquerda','direita'):
                raise ValueError('Digite esquerda ou direita, olhando o móvel de frente.')
            result[key]=side
        else:
            result[key]=mm(raw)
    return result
