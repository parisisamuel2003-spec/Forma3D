"""Fusion of AI observations and geometric scale from orthographic views."""
import math
from statistics import median
from cabinet import FIELDS, REQUIRED, number

AXIS={'front':('largura_mm','altura_mm'),'side':('profundidade_mm','altura_mm'),
      'top':('largura_mm','profundidade_mm')}
NAMES={'front':'frontal','side':'lateral','top':'superior'}
ALIASES={'largura_total':'largura_mm','largura_total_mm':'largura_mm',
         'altura_total':'altura_mm','altura_total_mm':'altura_mm',
         'profundidade_total':'profundidade_mm','profundidade_total_mm':'profundidade_mm'}

def calibratable(fact, image_size):
    scale=fact.get('image_scale')
    if not isinstance(scale,dict) or scale.get('view') not in AXIS or scale.get('complete') is not True:
        return None
    box=scale.get('outline')
    if not isinstance(box,list) or len(box)!=4 or any(isinstance(n,bool) or not isinstance(n,(int,float)) or not math.isfinite(n) or not 0<=n<=1000 for n in box):
        return None
    l,t,r,b=box
    if min(r-l,b-t)<90 or min(l,t,1000-r,1000-b)<5:
        return None
    w,h=image_size
    if min(w,h)<=0: return None
    return scale['view'],(r-l)*w/1000,(b-t)*h/1000

def fuse(observations, known, tiers, blocked, user_values=None):
    dimensions={}; origin={}; warnings=[]; equations=[]
    rejected={ALIASES.get(k,k) for k in blocked}.intersection(REQUIRED)
    supplied={k:number(k,v) for k,v in (user_values or {}).items() if k in REQUIRED and v is not None}
    for key in REQUIRED:
        vals=[]
        for k,v in known.items():
            if ALIASES.get(k,k)==key:
                vals.append((v,tiers.get(k,'lida')))
        for fact,_ in observations:
            for name in ('visual_volume','cabinet'):
                data=fact.get(name)
                if isinstance(data,dict) and data.get(key) is not None:
                    vals.append((data[key],'lida'))
        good=[]
        for v,s in vals:
            try: good.append((number(key,v),s))
            except ValueError: continue
        if key in supplied:
            dimensions[key]=supplied[key];origin[key]='informada'
            if key in rejected or any(abs(v-supplied[key])>.5 for v,_ in good):
                warnings.append(f'{FIELDS[key]}: a medida informada prevaleceu sobre cotas divergentes.')
            rejected.discard(key)
        elif key in rejected or good and max(v for v,_ in good)-min(v for v,_ in good)>.5:
            rejected.add(key);warnings.append(f'{FIELDS[key]}: vistas divergentes; confirme a medida.')
        elif good:
            dimensions[key],origin[key]=max(good,key=lambda v:v[1]=='calculada')
    for index,(fact,size) in enumerate(observations,1):
        c=calibratable(fact,size)
        if not c: continue
        view,d1,d2=c;a,b=AXIS[view]
        equations.append((a,b,d1,d2,index,view))
    # Estimate only from orthogonal, complete silhouettes, never from a perspective shot.
    # Use at most one shared-axis transfer across a second image; excess discrepancies stay unresolved.
    for level in (0,1):
        missing=set(REQUIRED)-dimensions.keys()-rejected
        proposals={}
        for a,b,d1,d2,index,view in equations:
            for src,dst,rs,rd in ((a,b,d1,d2),(b,a,d2,d1)):
                if src not in dimensions or dst not in missing or origin[src]=='estimada por duas vistas': continue
                previous=origin[src].startswith('estimada')
                if previous!=(level==1): continue
                value=dimensions[src]*rd/rs
                if 1<=value<=15000:
                    proposals.setdefault(dst,[]).append((value,index,view,src))
        for key,values in proposals.items():
            m=median(v[0] for v in values)
            # Do not average significantly inconsistent views into false precision.
            if max(v[0] for v in values)-min(v[0] for v in values)>m*.08:
                rejected.add(key);warnings.append(f'{FIELDS[key]}: escalas de imagem divergentes; informe a cota.')
                continue
            dimensions[key]=round(m,1);origin[key]='estimada por duas vistas' if level else 'estimada pela imagem'
            warnings.append(f'{FIELDS[key]} ≈ {m:.1f} mm — {origin[key]}, vista '+', '.join(f'{v[1]} ({NAMES[v[2]]})' for v in values)+'.')
    return dimensions,origin,warnings,rejected
