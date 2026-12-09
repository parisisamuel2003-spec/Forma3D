"""Recover one shelf level from corroborated *written* lower chains."""
import io,re
from collections import Counter
from decimal import Decimal
import fitz
import numpy as np
from PIL import Image,ImageOps
from labelled_dimensions import normalized
from cabinet_outline_anchors import rails

def components(ink):
 h,w=ink.shape
 ys,xs=np.nonzero(ink)
 seen=set()
 out=[]
 for yy,xx in zip(ys.tolist(),xs.tolist()):
  if (xx,yy) in seen:continue
  p=[(xx,yy)];seen.add((xx,yy));c=[]
  while p:
   x,y=p.pop();c.append((x,y))
   for dx,dy in ((-1,0),(1,0),(0,-1),(0,1)):
    i,j=x+dx,y+dy
    if 0<=i<w and 0<=j<h and (i,j) not in seen and ink[j,i]:
     seen.add((i,j));p.append((i,j))
  if len(c)>8:
   x,y=zip(*c);out.append((min(x),min(y),max(x)+1,max(y)+1,len(c)))
 return sorted(out)

def raster(p,x,y,half=9,z=9,off=0):
 clip=fitz.Rect(x-8,y+off-half,x-.40,y+off+half)
 pix=p.get_pixmap(matrix=fitz.Matrix(z,z),clip=clip,alpha=False)
 a=np.asarray(Image.frombytes('RGB',(pix.width,pix.height),pix.samples))
 dark=(a.max(axis=2)<140)&((a.max(axis=2)-a.min(axis=2))<26)
 return np.rot90(dark,k=3)


BASE_SPEC=re.compile(r'\bfechamento inferior(?:\s+e\s+prateleiras internas removiveis)?\s+em\s+'
                     r'(?:mdf|mdp|compensado)\s+(\d+(?:[.,]\d+)?)\s*(mm|cm)\b')


def _digits(p,x,y,tess,n,span,scale,unit):
    votes=[]
    sources=[]
    for z in (7,9,11):
        m=raster(p,x,y,10,z)
        cs=components(m)
        results=set()
        for i,(a,b,c,d,_pix) in enumerate(cs):
            if c-a>z*1.2 or d-b>z*1.2 or a==0 or i+n>=len(cs):
                continue
            chosen=cs[i+1:i+1+n]
            if any(f-e<z*2 or f-e>z*4.7 for e,u,f,v,w in chosen):
                continue
            baseline=int(np.median([v for e,u,f,v,w in chosen]))
            if abs(d-baseline)>z*.50 or any(abs(v-baseline)>z*.70 for e,u,f,v,w in chosen):
                continue
            if abs(sum(e+f for e,u,f,v,w in chosen)/(2*n)-m.shape[1]/2)>z*6:
                continue
            x0=chosen[0][0];x1=chosen[-1][2]
            y0=baseline-round(z*4.9);y1=baseline
            im=Image.fromarray(np.where(m[max(y0,0):y1,x0:x1],0,255).astype('uint8'))
            im=ImageOps.expand(im,z*2,255)
            buf=io.BytesIO();im.convert('RGB').save(buf,format='PNG')
            pic=fitz.Pixmap(buf.getvalue())
            with fitz.open('pdf',pic.pdfocr_tobytes(language='eng',tessdata=str(tess))) as d2:
                t=d2[0].get_text().strip().rstrip(',.')
            if not re.fullmatch(r'\d{'+str(n)+r'}',t):
                continue
            mm=float(Decimal('0.'+t)*unit)
            if mm>0 and abs(span-mm*scale)<=max(.22,span*.025):
                results.add(mm)
        if len(results)==1:
            votes.append(next(iter(results)))
            sources.append((x-8,y-10,x,y+10))
    if len(set(votes))==1 and len(votes)>=2:
        return votes[0],sources[0]
    return None


def _segments(page):
    v=[];h=[]
    for path in page.get_drawings():
        c=path['color']
        if not c:
            continue
        for row in path['items']:
            if row[0]!='l':
                continue
            a,b=row[1:]
            if max(c)-min(c)>.35 and path['fill'] is None and abs(a.x-b.x)<.12 and abs(a.y-b.y)>1:
                v.append((a.x,min(a.y,b.y),max(a.y,b.y)))
            if max(c)<.12 and abs(a.y-b.y)<.12 and abs(a.x-b.x)>10:
                h.append((a.y,min(a.x,b.x),max(a.x,b.x)))
    return sorted(set(v)),sorted(set(h))


def _level(page,view,overall,vertical,horizontal,thick,base,body_height,require_depth):
    cut=[(abs(a[1]-b[1]),a,b) for axis,a,b in overall
         if axis==1 and fitz.Point(a) in view and fitz.Point(b) in view]
    if not cut:
        return None
    length,a,b=max(cut)
    top,end=sorted((a[1],b[1]))
    scale=length/body_height
    matching=[]
    for x,lo,hi in vertical:
        if not (.07*length<x-a[0]<.32*length and top<lo<hi<end and length*.20<hi-lo<length*.67):
            continue
        above=[k for xx,k,l in vertical if abs(xx-x)<.13 and abs(l-lo)<.15
               and abs((l-k)-thick*scale)<.19]
        below=[l for xx,k,l in vertical if abs(xx-x)<.13 and abs(k-hi)<.15
               and abs((l-k)-base*scale)<.19]
        if len(above)!=1 or len(below)!=1:
            continue
        edge=[]
        for yy in (lo,above[0]):
            possible=[(i,j) for y,i,j in horizontal if abs(y-yy)<.21
                      and view.x0<=i<j<=view.x1 and i>x+5
                      and (not require_depth or abs((j-i)-require_depth*scale)<.33)]
            edge.append(possible)
        if not any(abs(i-k)<.23 and abs(j-l)<.23 for i,j in edge[0] for k,l in edge[1]):
            continue
        y2=below[0]
        if end-y2<length*.022 or end-y2>length*.20:
            continue
        marked_base=any(abs(xx-x)<.13 and abs(k-y2)<.16 and abs(l-end)<.16 for xx,k,l in vertical)
        matching.append((x,lo,hi,y2,end,scale,marked_base))
    return matching[0] if len(matching)==1 else None


def read_position(page,views,shelf,body_mm,tess,unit):
    if unit!='m':
        return None
    if not shelf.get('cut_views') or not 100<=body_mm<=3500:
        return None
    base_values={float(Decimal(v.replace(',','.')))*(10 if u=='cm' else 1)
                 for v,u in BASE_SPEC.findall(' '.join(normalized(page.get_text()).split()))}
    if len(base_values)!=1:
        return None
    base=next(iter(base_values))
    th=shelf['thickness_mm']
    r=list(rails(page));v,h=_segments(page)
    by_cut={}
    for key,region in views.items():
        if not key.startswith('corte'):
            continue
        lateral=key in shelf['cut_views']
        chain=_level(page,region,r,v,h,th,base,body_mm,shelf['depth_mm'] if lateral else None)
        if chain is None:
            continue
        x,y_top,y_bot,y_base,y_end,scale,has_base=chain
        gap=_digits(page,x,(y_top+y_bot)/2,tess,3,y_bot-y_top,scale,1000)
        if not gap:
            continue
        foot=None
        if lateral and has_base:
            # Short values may be printed beyond their rail.
            foot=_digits(page,x,y_end+(y_end-y_base)*.93,tess,2,y_end-y_base,scale,1000)
        by_cut[key]=(gap,foot,(y_end-y_base)/scale)
    feet={foot[0] for _,foot,_ in by_cut.values() if foot}
    gaps={gap[0] for gap,_,_ in by_cut.values()}
    if len(by_cut)<2 or len(feet)!=1 or len(gaps)!=1:
        return None
    foot=feet.pop()
    if any(abs(pl- foot)>4 for _,_,pl in by_cut.values()):
        return None
    gap=gaps.pop()
    low=foot+base+gap
    if not 0<low<low+th<body_mm:
        return None
    region=by_cut[next(k for k in by_cut if k in shelf['cut_views'])][0][1]
    return {'z_mm':low,'top_mm':low+th,'lower_elements_mm':[foot,base,gap],
            'views':sorted(by_cut),'focus':tuple(n/d for n,d in zip(region,(page.rect.width,page.rect.height)*2))}
