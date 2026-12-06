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

# Normalized bounds and pixel ratios are approximate, never fabrication measurements.
MAX_SCALE_DRIFT = .08

def _apart(a, b):
    return abs(a-b) / ((a+b)/2) > MAX_SCALE_DRIFT

def _compatible(proposals):
    values=[p[0] for p in proposals]
    return not _apart(min(values),max(values))

def _explicit(fact, key):
    for name in ('visual_volume','cabinet'):
        data=fact.get(name)
        if isinstance(data,dict) and data.get(key) is not None:
            try: yield number(key,data[key])
            except ValueError: pass

def fuse(observations, known, tiers, blocked, user_values=None):
    dimensions={}; origin={}; warnings=[]; equations=[]
    rejected={ALIASES.get(k,k) for k in blocked}.intersection(REQUIRED)
    supplied={k:number(k,v) for k,v in (user_values or {}).items() if k in REQUIRED and v is not None}
    for key in REQUIRED:
        good=[(v,'lida') for fact,_ in observations for v in _explicit(fact,key)]
        for k,v in known.items():
            if ALIASES.get(k,k)==key and v is not None:
                try: good.append((number(key,v),tiers.get(k,'lida')))
                except ValueError: pass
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
        view,d1,d2=c; a,b=AXIS[view]
        has_a,has_b=a in dimensions,b in dimensions
        # Two measured axes test whether the view is suitable for scaling at all.
        # A shared printed cota that differs materially from a confirmed dimension
        # is also a mismatch signal even if the absolute scale is not known.
        mismatch=(has_a and has_b and _apart(dimensions[a]/d1,dimensions[b]/d2)
                  or any(_apart(dimensions[k],v) for k in (a,b) if k in dimensions for v in _explicit(fact,k)))
        if mismatch:
            warnings.append(f'Vista {index} ({NAMES[view]}): escala incompatível com as cotas; proporções não utilizadas.')
            continue
        equations.extend(((a,b,d2/d1,index,view),(b,a,d1/d2,index,view)))
    missing=set(REQUIRED)-dimensions.keys()-rejected
    direct={}; cross={}
    for src,dst,ratio,idx,view in equations:
        if src in dimensions and not origin[src].startswith('estimada') and dst in missing:
            value=dimensions[src]*ratio
            if 1<=value<=15000: direct.setdefault(dst,[]).append((value,idx,view,src))
    # Compare every simple path from a measured axis, including alternate two-view
    # paths to a dimension which already has a direct estimate. Never let an
    # inconsistent intermediate dimension calibrate another view.
    for mid,dst,ratio,idx,view in equations:
        parents=direct.get(mid)
        if dst not in missing or not parents or not _compatible(parents): continue
        for value,prev_idx,prev_view,src in parents:
            if idx==prev_idx or dst==src: continue
            value*=ratio
            if 1<=value<=15000: cross.setdefault(dst,[]).append((value,idx,view,mid,prev_idx,prev_view))
    for key in REQUIRED:
        if key not in missing: continue
        primary=direct.get(key,[]); secondary=cross.get(key,[])
        options=primary+secondary
        if not options: continue
        if not _compatible(options):
            rejected.add(key)
            warnings.append(f'{FIELDS[key]}: proporções das vistas divergentes; informe só esta cota.')
            continue
        use=primary or secondary
        m=median(v[0] for v in use)
        dimensions[key]=round(m,1)
        origin[key]='estimada pela imagem' if primary else 'estimada por duas vistas'
        sources={(r[1],r[2]) for r in options}|{(r[4],r[5]) for r in secondary}
        warnings.append(f'{FIELDS[key]} ≈ {m:.1f} mm — {origin[key]}, vista '+', '.join(f'{i} ({NAMES[v]})' for i,v in sorted(sources))+'.')
    return dimensions,origin,warnings,rejected
