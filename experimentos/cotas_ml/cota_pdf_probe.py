"""Read-only probe for vector PDF drawings. Not an input to the CAD generator."""
import json,math,re
from pathlib import Path
from cota_rank import Label,Line,rank

MEASURE=re.compile(r'^\d{1,5}(?:[,.]\d{1,3})?\s*(?:mm|cm|m)$',re.I)

def endpoints(line,tick):
    ux,uy=line.x2-line.x1,line.y2-line.y1
    vx,vy=tick.x2-tick.x1,tick.y2-tick.y1
    u,v=math.hypot(ux,uy),math.hypot(vx,vy)
    cross=abs(ux*vy-uy*vx)/(u*v)
    if cross<.36:return ()
    # Either a tick endpoint or a tick crossing near the rail endpoint.
    marks=[]
    for i,(x,y) in enumerate(((line.x1,line.y1),(line.x2,line.y2))):
        a,b=x-tick.x1,y-tick.y1
        along=(a*vx+b*vy)/v
        d=abs(a*vy-b*vx)/v
        if d<=2.2 and -2.2<=along<=v+2.2:
            marks.append(i)
    return marks

def read_page(page):
    seen=set();lines=[];ticks=[]
    for path in page.get_drawings():
        for item in path['items']:
            if item[0]!='l':continue
            a,b=item[1:]
            p=tuple(sorted(((float(a.x),float(a.y)),(float(b.x),float(b.y)))))
            if p in seen:continue
            seen.add(p)
            if len(seen)>700:return [],[]
            (x1,y1),(x2,y2)=p
            length=math.hypot(x2-x1,y2-y1)
            if 3<=length<=18:ticks.append(Line(x1,y1,x2,y2,0))
            if length>=26:lines.append(Line(x1,y1,x2,y2,0))
    rails=[Line(line.x1,line.y1,line.x2,line.y2,
                len({i for tick in ticks for i in endpoints(line,tick)})) for line in lines]
    labels=[]
    for block in page.get_text('dict',flags=0).get('blocks',[]):
        for row in block.get('lines',[]):
            text=' '.join(s['text'].strip() for s in row['spans']).strip()
            if not MEASURE.fullmatch(text):continue
            x0,y0,x1,y1=row['bbox']
            if len(labels)>=60:return [],[]
            dx,dy=row['dir']
            size=max(s['size'] for s in row['spans'])
            if size>=1:
                labels.append((text,Label((x0+x1)/2,(y0+y1)/2,size,math.atan2(dy,dx))))
    return labels,rails

def report(page,model):
    labels,rails=read_page(page)
    answer=[]
    for text,label in labels:
        candidate=rank(label,rails,model)
        answer.append({'label':text,'rail':None if candidate is None else vars(rails[candidate]),
                       'can_modify_model':False})
    return answer

if __name__=='__main__':
    import argparse
    import fitz
    ap=argparse.ArgumentParser()
    ap.add_argument('pdf',type=Path)
    ap.add_argument('--page',type=int,default=1)
    args=ap.parse_args()
    model=json.loads(Path(__file__).with_name('cota_rank_model.json').read_text())
    with fitz.open(args.pdf) as doc:
        if not 1<=args.page<=len(doc):ap.error('page out of range')
        print(json.dumps(report(doc[args.page-1],model),ensure_ascii=False,indent=2))
