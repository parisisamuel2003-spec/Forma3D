"""Conservative contour evidence for single, explicitly cotated panels."""
import re

from geometry_evidence import Footprint, SIDE_WIDTH, DEPTH, expected_profile, millimetres
from labelled_dimensions import normalized
from part_recovery import box,data_for
from single_panel import lines_for

NUM=r'(\d{1,5}(?:[.,]\d{1,3})?)\s*(mm|cm|m)'
THICK=re.compile(rf'(?m)^\s*espessura da chapa\s*:\s*{NUM}\s*\.?\s*$')
TRAP_TITLE=re.compile(r'^(?:painel frontal trapezoidal|chapa trapezoidal unica)\.?$')
TRAP_KEYS={
    'bottom':('base inferior','Qual é a largura da base inferior do painel, em mm?'),
    'top':('base superior','Qual é a largura da base superior do painel, em mm?'),
    'height':('altura','Qual é a altura do painel, em mm?'),
    'offset':('deslocamento da base superior','A quantos mm da borda esquerda começa a base superior?'),
    'thick':('espessura','Qual é a espessura do painel, em mm?'),
}

def confirmed(instructions, question):
    vals=set();prefix=question+':'
    for row in instructions.splitlines():
        row=row.strip()
        if row.startswith(prefix):
            raw=row[len(prefix):].strip()
            if m:=re.fullmatch(r'(\d{1,5}(?:[.,]\d{1,3})?)\s*(mm|cm|m)?',raw,re.I):
                vals.add(millimetres(m[1],(m[2] or 'mm').lower()))
    return next(iter(vals)) if len(vals)==1 else None

def u_plan(foot,texts,axes,instructions=''):
    if not foot or foot.kind!='u':return None
    w,d,h=(axes.get(k) for k in ('largura_mm','profundidade_mm','altura_mm'))
    if not all(isinstance(n,(int,float)) and 0<n<=15000 for n in (w,d,h)):
        return None
    sources=[normalized(x.split('\nPosições de cotas',1)[0][:4000]) for x in texts]
    if not any(re.search(r'(?m)^\s*tampo unico em u\s*\.?\s*$',x) for x in sources):
        return None
    if any(re.search(r'\b(?:dois tampos|dois modulos|dois paineis|modulo separado|retorno independente|pes|apoios|gavetas|furos?|vazad\w*|arco|curv\w*)\b',x) for x in sources):
        return None
    thick={millimetres(m[1],m[2]) for x in sources for m in THICK.finditer(x)}
    depth={millimetres(m[1],m[2]) for x in sources for m in DEPTH.finditer(x)}
    if len(thick)!=1 or len(depth)!=1:return None
    t=next(iter(thick))
    rear=next(iter(depth))
    if not (0<t<=100 and abs(t-h)<=.01 and 0<rear<d):return None
    widths={side:{millimetres(m[2],m[3]) for x in sources for m in SIDE_WIDTH.finditer(x) if m[1]==side}
            for side in ('esquerdo','direito')}
    if not any(widths.values()) or any(len(v)>1 for v in widths.values()):return None
    qs=[];known={}
    for side in widths:
        if widths[side]:
            val=next(iter(widths[side]))
        else:
            q=Footprint('u',missing_side=side).question()
            val=confirmed(instructions,q)
            other=next(iter(widths['esquerdo' if side=='direito' else 'direito']))
            if val is None or not 0<val<w-other:
                qs.append(q);continue
        known[side]=val
    notes=['Prévia do tampo único em U pelas medidas informadas; sem apoios ou ferragens.']
    if qs:return [],qs,notes
    pts=expected_profile(Footprint('u',depth=rear,left=known['esquerdo'],right=known['direito']),w,d)
    if pts is None:return None
    part=box('Tampo único em U',(0,0,0),(w,d,t))
    part.update(shape='profile',profile={'plane':'xy','points_mm':pts})
    return [part],[],notes

def trap_evidence(text):
    rows=lines_for(text)
    if sum(bool(TRAP_TITLE.fullmatch(row)) for row in rows)!=1:return None
    values={key:set() for key in TRAP_KEYS}
    for row in rows:
        if TRAP_TITLE.fullmatch(row) or row in ('vista frontal','vista lateral'):
            continue
        for key,(label,_) in TRAP_KEYS.items():
            if m:=re.fullmatch(rf'{label}\s*:\s*{NUM}\.?',row):
                values[key].add(millimetres(m[1],m[2]));break
        else:return None
    if any(len(v)>1 for v in values.values()):return None
    known={key:next(iter(v)) for key,v in values.items() if v}
    return known if len(known)>=4 else None

def trap_model(base,instructions=''):
    vals=dict(base)
    qs=[]
    for key,(_,q) in TRAP_KEYS.items():
        if key not in vals:
            value=confirmed(instructions,q)
            if value is None:qs.append(q)
            else:vals[key]=value
    if qs:
        return {'unit':'mm','questions':qs,'pieces':[],'overall_mm':[],
                'warnings':['A vista frontal só será reconstruída com todas as cotas do trapézio.']}
    w,a,h,x,t=(vals[k] for k in TRAP_KEYS)
    if not (0<a<w<=15000 and 0<h<=15000 and 1<=t<=100 and 0<=x<=w-a):
        missing=[q for k,(_,q) in TRAP_KEYS.items() if k not in base]
        if missing:
            return {'unit':'mm','questions':missing,'pieces':[],'overall_mm':[],
                    'warnings':['A cota informada não pode produzir um painel trapezoidal dentro dos limites.']}
        return None
    part=box('Painel frontal trapezoidal',(0,0,0),(w,t,h))
    part.update(shape='profile',profile={'plane':'xz','points_mm':[(0,0),(w,0),(x+a,h),(x,h)]})
    result=data_for([part],['Prévia da chapa frontal inclinada; não foram inferidos outros módulos.'])
    return {**result,'visual_draft':{'kind':'measured_parts','model':result}}

SHELF_TITLE='estante aberta de uma coluna sem fundo'
SHELF_PROOF={'prateleiras na profundidade total','chapas horizontais entre as laterais'}

def shelf_model(text):
    """Only a single bay with explicit construction and every shelf height."""
    rows=lines_for(text)
    if rows.count(SHELF_TITLE)!=1 or not SHELF_PROOF.issubset(rows):return None
    names={'largura':'w','altura':'h','profundidade':'d','espessura das chapas':'t'}
    values={}; levels={}
    for row in rows:
        if row==SHELF_TITLE or row in SHELF_PROOF or row in ('vista frontal','vista lateral'):
            continue
        if size:=re.fullmatch(rf'(largura|altura|profundidade|espessura das chapas)\s*:\s*{NUM}',row):
            k=names[size[1]]
            if k in values:return None
            values[k]=millimetres(size[2],size[3])
        elif position:=re.fullmatch(rf'altura da face inferior da prateleira (\d{{1,2}})\s*:\s*{NUM}',row):
            n=int(position[1])
            if n in levels:return None
            levels[n]=millimetres(position[2],position[3])
        else:return None
    if len(values)!=4 or not (2<=len(levels)<=8 and set(levels)==set(range(1,len(levels)+1))):return None
    w,h,d,t=(values[k] for k in ('w','h','d','t'))
    if not (1<=t<=100 and 2*t<w<=15000 and 2*t<h<=15000 and t<d<=15000):return None
    positions=[0]+[levels[n] for n in range(1,len(levels)+1)]+[h-t]
    if not all(b-a>=t for a,b in zip(positions,positions[1:])):
        return None
    parts=[box('Lateral esquerda',(0,0,0),(t,d,h)),box('Lateral direita',(w-t,0,0),(t,d,h))]
    parts.extend(box(name,(t,0,z),(w-2*t,d,t)) for z,name in zip(
        positions,['Base']+[f'Prateleira {i}' for i in range(1,len(levels)+1)]+['Tampo']))
    data=data_for(parts,['Estante de uma coluna: posições cotadas a partir da base; sem fundo e sem ferragens.'])
    return {**data,'visual_draft':{'kind':'measured_parts','model':data}}
