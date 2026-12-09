"""Read one traced shelf callout; never substitute the cabinet opening for the shelf."""
import re
from collections import Counter
from decimal import Decimal,InvalidOperation

import fitz
from labelled_dimensions import normalized


MATERIAL=re.compile(r'\bprateleira\s+removivel\s+(?:de\s+|com profundidade\s+de\s+)'
    r'(\d+(?:[.,]\d+)?)\s*(mm|cm|m)\s+em\s+(?:mdf|mdp|compensado)\s+'
    r'(\d+(?:[.,]\d+)?)\s*(mm|cm|m)\b')
SPEC=re.compile(r'\bprateleiras?\s+(?:internas?\s+)?removive(?:is|l)\s+em\s+'
    r'(?:mdf|mdp|compensado)\s+(\d+(?:[.,]\d+)?)\s*(mm|cm|m)\b')
VALUE=re.compile(r'^(\d{1,4}(?:[.,]\d{1,2})?)\s*(mm|cm|m)?$')
SCALE={'mm':Decimal(1),'cm':Decimal(10),'m':Decimal(1000)}


def _mm(s,u):
    return float(Decimal(s.replace(',','.'))*SCALE[u or 'mm'])


def _rows(page):
    for block in page.get_text('dict',flags=0)['blocks']:
        for line in block.get('lines',[]):
            s=normalized(' '.join(x['text'] for x in line['spans'])).strip()
            yield s,tuple(line['bbox'])


def _ocr(page,rect,tess,zoom):
    p=page.get_pixmap(matrix=fitz.Matrix(zoom,zoom),clip=rect,alpha=False)
    with fitz.open('pdf',p.pdfocr_tobytes(language='por+eng',tessdata=str(tess))) as d:
        s=d[0].get_text(sort=True)
    return ' '.join(normalized(s).split())


def harvest(page,view_bounds,tess):
    """Only width remains unknown; output evidence, not a manufactured part."""
    spec={_mm(x,u) for x,u in SPEC.findall(' '.join(normalized(page.get_text()).split()))}
    if len(spec)!=1:
        return None
    sections={k:r for k,r in view_bounds.items() if k.startswith('corte')}
    if not sections:
        return None
    rows=list(_rows(page))
    labels=[(m[1],r) for s,r in rows if (m:=re.fullmatch(r'detalhe\s+(\d{1,2})',s))]
    if not 1<=len(labels)<=8 or len({key for key,_ in labels})!=len(labels):
        return None
    links={}
    for name,r in sections.items():
        # Inspect the upper portion of the section, excluding view caption.
        # DET. numbers must be printed along with the shelf callout in this view.
        from cabinet_outline_anchors import rails
        extents=[(abs(a[1]-b[1]),a,b) for axis,a,b in rails(page)
                 if axis==1 and fitz.Point(a) in r and fitz.Point(b) in r]
        if not extents:
            continue
        span,a,b=max(extents)
        visible=(fitz.Rect(a[0]-span*.28,min(a[1],b[1])-span*.57,
                           a[0]+span*1.77,max(a[1],b[1])-span*.04)&r)
        reads=[_ocr(page,visible,tess,z) for z in (4,6)]
        if not any('prateleira' in t and 'removivel' in t for t in reads):
            continue
        top=min(a[1],b[1])
        tag=fitz.Rect(a[0]+span*1.165,top-span*.182,a[0]+span*1.68,top+span*.145)&r
        tags=[_ocr(page,tag,tess,z) for z in (5,7,9)]
        keys=Counter(int(v) for t in tags for v in set(re.findall(r'\bdet\.?\s*(\d{1,2})\b',t)))
        for key,n in keys.items():
            if n>=2:
                links.setdefault(key,set()).add(name)
    found=[]
    for key,r in labels:
        if int(key) not in links:
            continue
        prior=max((b[1] for _,b in labels if abs(b[0]-r[0])<24 and b[1]<r[1]-50),default=r[1]-155)
        pitch=r[1]-prior
        if not 65<=pitch<=235:
            continue
        # The box is relative to the heading; the regex still requires the
        # named shelf and its material to avoid borrowing the nearby door's 18 mm.
        clip=fitz.Rect(r[0]-15,r[1]-pitch*.79,r[0]+97,r[1]-pitch*.28)&page.rect
        reds=[]
        for zoom in (4,6):
            s=_ocr(page,clip,tess,zoom)
            vals={(_mm(d,du),_mm(t,tu)) for d,du,t,tu in MATERIAL.findall(s)}
            reds.append(vals)
        if len(reds[0])!=1 or reds[0]!=reds[1]:
            continue
        depth,thickness=next(iter(reds[0]))
        if thickness not in spec or not 75<=depth<=1600 or not 3<=thickness<=80:
            continue
        found.append({'depth_mm':depth,'thickness_mm':thickness,'detail':key,'cut_views':sorted(links[int(key)]),
                      'focus':tuple(n/d for n,d in zip(clip,(page.rect.width,page.rect.height)*2))})
    return found[0] if len(found)==1 else None


def build(evidence,width_answer,body_depth,body_width):
    if not evidence or not (m:=VALUE.fullmatch(width_answer.strip().lower())):
        return None
    try:
        w=_mm(*m.groups())
    except (InvalidOperation,ValueError,OverflowError):
        return None
    d=evidence['depth_mm']; t=evidence['thickness_mm']
    if not (50<=w<body_width and 75<=d<body_depth and 3<=t<=80 and min(w,d)>2*t):
        return None
    dims=[w,d,t]
    return {'kind':'partial','native_reference_volume':'chapa','model':{
              'unit':'mm','overall_mm':dims,'pieces':[{'name':'Prateleira removível',
              'shape':'box','origin_mm':[0,0,0],'size_mm':dims}], 'questions':[],
              'warnings':['Largura informada pelo usuário. Altura e posição de montagem não confirmadas.']}}
