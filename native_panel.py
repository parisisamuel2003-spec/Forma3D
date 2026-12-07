"""Trust narrowly structured vector sheets, never pixel scale or ML guesses.

Two explicitly labelled views of a single rectangular panel, rect outlines,
extension alignment and two visible endpoint marks support numeric rails.
Anything outside that contract goes through the normal reader.
"""
import math
import re
from labelled_dimensions import normalized, VALUE
from part_recovery import mm
from single_panel import TITLE, Q, model

VIEW_HEADS=('vista superior','vista frontal')
NUMBER=re.compile(r'\d{1,5}(?:[.,]\d{1,3})?\s*(?:mm|cm|m)\.?',re.I)
QUESTIONS={'largura_mm':'Qual é a largura da chapa retangular, em mm?',
           'profundidade_mm':Q,
           'altura_mm':'Qual é a espessura da chapa retangular, em mm?'}

def _rows(page):
    for b in page.get_text('dict',flags=0).get('blocks',[]):
        for row in b.get('lines',[]):
            line=normalized(' '.join(s['text'].strip() for s in row['spans'])).strip()
            if line:
                x0,y0,x1,y1=row['bbox']
                yield line,((x0+x1)/2,(y0+y1)/2),max(s['size'] for s in row['spans'])

def _marker(rail_end,segment,axis):
    (x1,y1),(x2,y2)=segment
    dx,dy=x2-x1,y2-y1
    length=math.hypot(dx,dy)
    if not 3<=length<=16 or abs((dy,dx)[axis])/length<.34:return False
    x,y=rail_end[0]-x1,rail_end[1]-y1
    return (-2.2<=(x*dx+y*dy)/length<=length+2.2 and abs(x*dy-y*dx)/length<=1.8)

def _rails(views,segments):
    for a,b in segments:
        dims=[abs(a[i]-b[i]) for i in (0,1)]
        axis=int(dims[1]>dims[0]);fixed=1-axis
        if dims[fixed]>.7 or dims[axis]<26:continue
        if not all(any(_marker(end,t,axis) for t in segments) for end in (a,b)):continue
        candidates=[]
        for vi,r in enumerate(views):
            lo,hi=(r[axis],r[axis+2])
            if abs(min(a[axis],b[axis])-lo)>3 or abs(max(a[axis],b[axis])-hi)>3:continue
            x=(a[fixed]+b[fixed])/2
            pad=max(r[fixed]-x,x-r[fixed+2])
            if 4<=pad<=60:
                candidates.append((vi,axis))
        if len(candidates)==1:
            yield a,b,candidates[0]

def _assign(labels,rails):
    dims={key:set() for key in QUESTIONS}
    used=set()
    for token,(x,y),size in labels:
        loc=(x,y);options=[]
        for i,(a,b,(view,axis)) in enumerate(rails):
            fixed=1-axis;lo,hi=sorted((a[axis],b[axis]))
            if not lo+2<=loc[axis]<=hi-2:continue
            across=abs(loc[fixed]-(a[fixed]+b[fixed])/2)
            if .18*size<=across<=2.3*size:
                offset=abs(loc[axis]-(lo+hi)/2)/(hi-lo)
                options.append((across/size+.6*offset,i))
        options.sort()
        if not options or (len(options)>1 and options[1][0]-options[0][0]<.42):return None
        i=options[0][1]
        if i in used:return None
        used.add(i)
        view,axis=rails[i][2]
        key='largura_mm' if axis==0 else ('profundidade_mm' if view==0 else 'altura_mm')
        try:dims[key].add(mm(token.rstrip('.')))
        except ValueError:return None
    if any(len(s)>1 for s in dims.values()):return None
    return {k:next(iter(s)) for k,s in dims.items() if s}

def extract(page):
    # Do not interpret mixed raster/vector sheets using only the vector layer.
    if page.rotation or page.get_images():return None
    rows=list(_rows(page))
    if len(rows)>26 or sum(bool(TITLE.fullmatch(r[0])) for r in rows)!=1:return None
    heads={}
    labels=[]
    for row in rows:
        text,(_,y),size=row
        if TITLE.fullmatch(text):continue
        if text in VIEW_HEADS and text not in heads:heads[text]=y
        elif NUMBER.fullmatch(text) and 5<=size<=40:labels.append(row)
        else:return None
    if set(heads)!=set(VIEW_HEADS) or not heads[VIEW_HEADS[0]]<heads[VIEW_HEADS[1]]:return None
    rects=[];seg=set()
    for path in page.get_drawings():
        for item in path['items']:
            if item[0]=='re':
                rects.append(tuple(item[1]))
            elif item[0]=='l':
                seg.add(tuple(sorted((tuple(item[1]),tuple(item[2])))))
            else:
                return None # possible hole, curve, or other unsupported geometry
            if len(rects)>2 or len(seg)>140:return None
    if len(rects)!=2:return None
    top,front=sorted(rects,key=lambda r:r[1])
    if not heads[VIEW_HEADS[0]]<top[1]<top[3]<heads[VIEW_HEADS[1]]<front[1]<front[3]:return None
    if any(r[2]-r[0]<26 or r[3]-r[1]<5 for r in (top,front)):return None
    for r in (top,front):
        if any(all(r[0]+1<x<r[2]-1 and r[1]+1<y<r[3]-1 for x,y in s) for s in seg):
            return None
    dims=_assign(labels,list(_rails((top,front),seg)))
    if dims is None or len(dims)<2:return None
    w,h=page.rect.width,page.rect.height
    regions={'largura_mm':top,'profundidade_mm':top,'altura_mm':front}
    # Without a missing dimension line, point only to the verified view, not a guessed arrow.
    focus={k:[max(0,r[0]-12)/w,max(0,r[1]-12)/h,min(w,r[2]+12)/w,min(h,r[3]+12)/h] for k,r in regions.items()}
    return {'axes':dims,'focus':focus}

def answer(evidence,instructions):
    dims=dict(evidence['axes'])
    missing=[k for k in QUESTIONS if k not in dims]
    if not missing:
        return model(dims)
    if len(missing)!=1:return None
    k=missing[0];q=QUESTIONS[k]
    vals=set()
    for line in instructions.splitlines():
        prefix=q+':'
        if line.strip().startswith(prefix):
            value=line.strip()[len(prefix):].strip()
            if re.fullmatch(VALUE,value,re.I):
                try:vals.add(mm(value))
                except ValueError:pass
    if len(vals)==1:
        if result:=model({**dims,k:next(iter(vals))}):
            return result
    return {'unit':'mm','questions':[q],'warnings':['As outras duas cotas vieram das linhas do PDF.'],
            'overall_mm':[],'pieces':[],'reference_focus':evidence['focus'][k]}
