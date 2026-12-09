"""Evidence-only partial extraction of drawer faces from ruled vector views."""
import io
import re
from collections import Counter, defaultdict

import fitz
import numpy as np
from PIL import Image, ImageOps

from cabinet_outline_anchors import _views
from cabinet_shelf_position import components
from labelled_dimensions import normalized

NOTE = re.compile(r'\b(tres|3)\s+gavetas\s+em\s+chapa\s+de\s+aco\s+com\s+frentes\s+em\s+mdf\s+(\d+(?:[.,]\d+)?)\s*mm\b')


def _chains(paths, view, cut):
    rails = defaultdict(set)
    black = []
    for pack in paths:
        c = pack['color']
        if not c or pack['fill'] is not None:
            continue
        for kind,*line in pack['items']:
            if kind != 'l':
                continue
            a,b=line
            if a not in view or b not in view:
                continue
            if max(c)-min(c)>.35 and abs(a.x-b.x)<.15 and 9<abs(a.y-b.y)<22:
                rails[round(a.x,2)].add(tuple(sorted((round(a.y,2),round(b.y,2)))))
            elif max(c)<.12 and abs(a.y-b.y)<.12 and (1.0<abs(a.x-b.x)<5 if cut else abs(a.x-b.x)>20):
                black.append((a.y,*sorted((a.x,b.x))))
    result=[]
    for x,values in rails.items():
        spans=sorted(values)
        for i in range(len(spans)-2):
            stack=spans[i:i+3]
            if any(abs(a[1]-b[0])>.16 for a,b in zip(stack,stack[1:])):
                continue
            levels=[stack[0][0]]+[b for a,b in stack]
            def nearby(y):
                return {(round(a,1),round(b,1)) for yy,a,b in black
                        if abs(yy-y)<.30 and ((4<x-b<35) if cut else (3<a-x<24))}
            common=set.intersection(*(nearby(y) for y in levels))
            if len(common)==1:
                result.append((x,stack,common.pop()))
    return result


def _read_height(page,x,lo,hi,tess,scale,*,corroborating=False):
    # Short adjacent labels intrude at the crop edges. Require a proven decimal
    # dot immediately before three baseline-aligned numeric glyph contours.
    seen=[]
    box=fitz.Rect(x-9,lo-2.8,x-.28,hi+3.3)
    for z in (7,9,11):
        pix=page.get_pixmap(matrix=fitz.Matrix(z,z),clip=box,alpha=False)
        rgb=np.asarray(Image.frombytes('RGB',(pix.width,pix.height),pix.samples))
        ink=np.rot90((rgb.max(2)<165)&(rgb.max(2)-rgb.min(2)<26),k=3)
        cs=components(ink)
        labels=set()
        candidates=[]
        for i,(a,b,c,d,_) in enumerate(cs):
            if a>0 and 0<c-a<=z*1.2 and 0<d-b<=z*1.2:
                digits=cs[i+1:i+4]
                if digits and 0<digits[0][0]-c<3*z and all(abs(v-d)<=.65*z for e,u,f,v,_ in digits):
                    candidates.append(digits)
        if corroborating:
            # One cut label's dot touches an adjacent label in this layout.
            # This route cannot establish the decimal, only corroborate printed
            # digits; the matching frontal label must prove its own decimal dot.
            visible=[r for r in cs if r[0]>0 and 3.4*z<=r[3]-r[1]<=5.8*z and 1*z<=r[2]-r[0]<=4.5*z]
            if len(visible)==3:
                candidates.append(visible)
        for digits in candidates:
            if len(digits)!=3 or any(not (3.4*z<=v-u<=5.8*z and 1*z<=f-e<=4.5*z) for e,u,f,v,_ in digits):
                continue
            if max(v for e,u,f,v,_ in digits)-min(v for e,u,f,v,_ in digits)>.65*z:
                continue
            e0=digits[0][0]; f1=digits[-1][2]
            a0=min(u for e,u,f,v,_ in digits); b1=max(v for e,u,f,v,_ in digits)
            if abs((e0+f1)/2-ink.shape[1]/2)>2.8*z:
                continue
            im=Image.fromarray(np.where(ink[a0:b1,e0:f1],0,255).astype('uint8'))
            buf=io.BytesIO()
            ImageOps.expand(im,z*4,255).convert('RGB').save(buf,format='PNG')
            with fitz.open('pdf',fitz.Pixmap(buf.getvalue()).pdfocr_tobytes(language='eng',tessdata=str(tess))) as doc:
                chars=doc[0].get_text().strip().rstrip('.,'+chr(176))
            if re.fullmatch(r'\d{3}',chars):
                mm=int(chars)
                # The written MDF thickness fixes the order of magnitude in the
                # side view. Geometry only rejects readings: never sets a cota.
                if 50<=mm<=600 and abs(mm*scale-(hi-lo))<=max(.45,(hi-lo)*.045):
                    labels.add(mm)
        if len(labels)==1:
            seen.extend(labels)
    if len(seen)>=2 and len(set(seen))==1:
        return seen[0],box
    return None


def inspect(page,tess):
    t=' '.join(normalized(page.get_text()).split())
    notes=NOTE.findall(t)
    if len(notes)!=1 or not re.search(r'\bgaveteiro\b',t) or page.rotation:
        return None
    thickness=float(notes[0][1].replace(',','.'))
    if not 10<=thickness<=50:
        return None
    views=_views(page)
    if 'vista frontal' not in views or 'corte a' not in views:
        return None
    paths=page.get_drawings()
    fronts=_chains(paths,views['vista frontal'],False)
    cuts=_chains(paths,views['corte a'],True)
    if len(fronts)!=1 or len(cuts)!=1:
        return None
    x,rows,_=fronts[0]
    cx,cr,(a,b)=cuts[0]
    scale=(b-a)/thickness
    if not .04<=scale<=.25:
        return None
    out=[]
    for i,((lo,hi),(c0,c1)) in enumerate(zip(rows,cr),1):
        f=_read_height(page,x,lo,hi,tess,scale)
        c=_read_height(page,cx,c0,c1,tess,scale,corroborating=True)
        if not f or not c or f[0]!=c[0]:
            return None
        focus=tuple(v/d for v,d in zip(f[1],(page.rect.width,page.rect.height)*2))
        out.append({'height_mm':f[0],'thickness_mm':thickness,'index':i,'focus':focus})
    return out


def entries(evidence):
    return [{'label':f"Frente de gaveta {e['index']} - falta largura",'focus':e['focus'],
             'drawer_front':e,'draft':None,
             'status':'Altura e espessura confirmadas; largura pendente.',
             'note':f"Altura {e['height_mm']:g} mm nas duas vistas; espessura {e['thickness_mm']:g} mm na nota. "
                    "Informe a largura desta frente, n\u00e3o a largura externa do gaveteiro."} for e in evidence]


def panel(evidence, width):
    if not isinstance(width,str) or not re.fullmatch(r'\d{2,4}(?:[.,]\d{1,2})?\s*(?:mm)?',width.strip(),re.I):
        return None
    w=float(re.sub(r'\s*mm$','',width.strip(),flags=re.I).replace(',','.'))
    if not 50<=w<=1500:
        return None
    dims=[w,evidence['thickness_mm'],evidence['height_mm']]
    return {'kind':'partial','native_reference_volume':'chapa','reference_section':evidence['index'],
            'model':{'unit':'mm','overall_mm':dims,'questions':[],'warnings':[],
                     'pieces':[{'name':f"Frente {evidence['index']} - largura informada pelo usuario",
                                'shape':'box','size_mm':dims,'origin_mm':[0,0,0]}]}}

