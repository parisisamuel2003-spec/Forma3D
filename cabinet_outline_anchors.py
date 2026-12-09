import io,re
import fitz
from PIL import Image,ImageOps
from decimal import Decimal
from collections import Counter, defaultdict
from labelled_dimensions import normalized
import numpy as np

from math import hypot

def rails(page):
    by_style=defaultdict(set)
    for pack in page.get_drawings():
        c=pack['color']
        if pack['fill'] is not None or not c or max(c)-min(c)<.35:
            continue
        for typ,*items in pack['items']:
            if typ=='l':
                a,b=(tuple(round(x,2) for x in p) for p in items)
                by_style[tuple(round(x,2) for x in c)].add(tuple(sorted((a,b))))
    for style,seg in by_style.items():
        if len(seg)>1500:continue
        hv=[[],[]]
        diagonal=[]
        for a,b in seg:
            dx,dy=[abs(a[i]-b[i]) for i in (0,1)]
            if dx<.18 and dy>=3:hv[1].append((a,b))
            elif dy<.18 and dx>=3:hv[0].append((a,b))
            elif 1<=dx<=4 and 1<=dy<=4 and .7<=dx/dy<=1.5:
                diagonal.append(((a[0]+b[0])/2,(a[1]+b[1])/2))
        for axis,lines in enumerate(hv):
            for a,b in lines:
                length=abs(a[axis]-b[axis])
                if not 22<=length<=370:continue
                def mark(e):
                    if not any(hypot(e[0]-x,e[1]-y)<.65 for x,y in diagonal):
                        return False
                    cross=1-axis
                    return any(abs(q[axis]-e[axis])<.65 and
                               min(q[cross],r[cross])<=e[cross]+1 and
                               max(q[cross],r[cross])>=e[cross]-1 and
                               abs(q[cross]-r[cross])>=5 for q,r in hv[cross])
                if all(mark(x) for x in (a,b)):
                    yield axis,a,b


HEAD=re.compile(r'(planta baixa|vista frontal|corte\s+[a-z])\Z')
SCALE=re.compile(r'(?:esc\.?\s*)?1\s*:\s*(\d{1,3})\Z')
UNIT=re.compile(r'\b(?:cotas|medidas)\s+em\s+(mm|cm|m|milimetros|centimetros|metros)\b')
FACTOR={'mm':Decimal(1),'cm':Decimal(10),'m':Decimal(1000)}
UNITS={'milimetros':'mm','centimetros':'cm','metros':'m'}


def _read(page,rail,tessdata,zoom,side):
    axis,a,b=rail
    x,y=((i+j)/2 for i,j in zip(a,b))
    clip=fitz.Rect(x-14,y-side,x+14,y-.5) if axis==0 else fitz.Rect(x-side,y-14,x-.5,y+14)
    pix=page.get_pixmap(matrix=fitz.Matrix(zoom,zoom),clip=clip,alpha=False)
    a=np.asarray(Image.frombytes('RGB',(pix.width,pix.height),pix.samples))
    black=(a.max(axis=2)<135)&((a.max(axis=2)-a.min(axis=2))<27)
    im=Image.fromarray(np.where(black,0,255).astype('uint8'))
    if axis:im=im.transpose(Image.Transpose.ROTATE_270)
    mask=np.asarray(im)<128
    cuts=np.flatnonzero(np.diff(np.r_[False,mask.any(axis=0),False].astype(np.int8)))
    slots=[]
    for lo,hi in cuts.reshape(-1,2):
        ix=np.flatnonzero(mask[:,lo:hi].any(axis=1))
        slots.append((int(lo),int(hi),int(ix[0]),int(ix[-1])+1))
    if not 3<=len(slots)<=4:
        return None
    dot,*digits=slots
    baseline=int(np.median([d[3] for d in digits]))
    height=int(np.median([d[3]-d[2] for d in digits]))
    if (height<zoom*2.5 or dot[3]-dot[2]>height*.23 or dot[1]-dot[0]>height*.23
        or abs(dot[3]-baseline)>height*.16 or dot[2]<baseline-height*.35
        or any(not (.7*height<=d[3]-d[2]<=1.32*height) or abs(d[3]-baseline)>height*.23 for d in digits)):
        return None
    # Separate the proven decimal mark from the digits so OCR cannot drop it.
    im=im.crop((digits[0][0],min(d[2] for d in digits),digits[-1][1],max(d[3] for d in digits)))
    im=ImageOps.expand(im,border=zoom*2,fill=255)
    buf=io.BytesIO()
    im.convert('RGB').save(buf,format='PNG')
    pix=fitz.Pixmap(buf.getvalue())
    with fitz.open('pdf',pix.pdfocr_tobytes(language='eng',tessdata=str(tessdata))) as doc:
        digits_out=doc[0].get_text().strip()
    if re.fullmatch(r'\d{'+str(len(digits))+r'}',digits_out):
        return '0.'+digits_out,tuple(clip)
    return None


def _views(page):
    rows=[]
    for block in page.get_text('dict',flags=0)['blocks']:
        for line in block.get('lines',[]):
            if abs(line['dir'][0]-1)>.01:
                continue
            s=normalized(' '.join(w['text'] for w in line['spans'])).strip().rstrip(':')
            rows.append((s,tuple(line['bbox']),max(w['size'] for w in line['spans'])))
    tagged=[]
    for name,r,size in rows:
        if not HEAD.fullmatch(name) or size<9:
            continue
        candidates=[(s,b) for s,b,_ in rows if SCALE.fullmatch(s)
                    and 0<b[1]-r[3]<25 and abs(b[0]-r[0])<14]
        tagged.append((name,r,size,int(SCALE.fullmatch(candidates[0][0])[1]) if len(candidates)==1 else None))
    if (sum(n=='planta baixa' for n,_,_,_ in tagged)!=1
        or sum(n=='vista frontal' for n,_,_,_ in tagged)!=1
        or not 3<=len(tagged)<=5 or len(set(n for n,_,_,_ in tagged))!=len(tagged)
        or len({scale for _,_,_,scale in tagged if scale is not None})>1
        or max(size for _,_,size,_ in tagged)>min(size for _,_,size,_ in tagged)*1.12):
        return {}
    ys=sorted(r[1] for _,r,_,_ in tagged)
    pitches=[b-a for a,b in zip(ys,ys[1:]) if b-a>65]
    relief=min(pitches) if pitches else page.rect.height*.36
    pitch_x=min((b[0]-a[0] for _,a,_,_ in tagged for _,b,_,_ in tagged
                 if abs(a[1]-b[1])<12 and b[0]-a[0]>44),default=page.rect.width*.27)
    out={}
    for name,r,_,_ in tagged:
        peers=[t[0] for _,t,_,_ in tagged if abs(t[1]-r[1])<12 and t[0]>r[0]+44]
        left=r[0]-10
        right=min(peers)-12 if peers else min(page.rect.width,r[0]+pitch_x-12)
        top=max(0,r[1]-relief+7)
        out[name]=fitz.Rect(left,top,right,r[1]-2)
    return out


def _same_scale(raw):
    # The physical PDF page may have been printed at a reduced size.
    # Use that only to reject inconsistent assignments; never derive a value.
    scales=[span/float(Decimal(token)) for span,token in raw]
    return max(scales)<=min(scales)*1.035


def inspect(page,tessdata,*,confirmed_unit=None):
    """Candidates from the longest marked rails in one plan and its elevations.

    Without an explicitly declared or user-confirmed unit, returns the
    printed tokens and the source rectangles but no dimensions in mm.
    This function intentionally never outputs manufacturing geometry.
    """
    if page.rotation:
        return None
    views=_views(page)
    if not views:
        return None
    segments=list(rails(page))
    checks=[('largura','planta baixa',0),('profundidade','planta baixa',1),
            ('altura','vista frontal',1)]
    checks.extend(('altura',name,1) for name in views if name.startswith('corte'))
    records=[]
    unread=[]
    for name,view,axis in checks:
        bounds=views[view]
        candidates=sorted((abs(b[axis]-a[axis]),a,b) for d,a,b in segments
                          if d==axis and fitz.Point(a) in bounds and fitz.Point(b) in bounds)
        if not candidates:
            if view.startswith('corte'):
                unread.append(view)
                continue
            return None
        span,a,b=candidates[-1]
        if len(candidates)>1 and candidates[-2][0]>.93*span:
            return None
        outputs=[_read(page,(axis,a,b),tessdata,z,side) for z,side in ((7,7),(10,7),(9,8))]
        valid=[r for r in outputs if r]
        if not valid or max(Counter(o[0] for o in valid).values())<2:
            if view.startswith('corte'):
                unread.append(view)
                continue
            return None
        token,n=Counter(o[0] for o in valid).most_common(1)[0]
        box=next(r[1] for r in valid if r[0]==token)
        records.append((name,view,token,box,span))
    if not any(v.startswith('corte') for _,v,_,_,_ in records):
        return None
    height={c for key,_,c,_,_ in records if key=='altura'}
    if len(height)!=1 or not _same_scale([(s,t) for _,_,t,_,s in records]):
        return None
    declared={UNITS.get(x,x) for x in UNIT.findall(normalized(page.get_text()))}
    if len(declared)>1 or (confirmed_unit and confirmed_unit not in FACTOR) or (declared and confirmed_unit and confirmed_unit not in declared):
        return None
    unit=next(iter(declared),confirmed_unit)
    evidence=[{'axis':key,'view':view,'printed':token,
               'page':page.number+1,'bbox_pt':box}
              for key,view,token,box,_ in records]
    if not unit:
        return {'mm':{},'evidence':evidence,'unread_views':unread,'question':'Em qual unidade estao as cotas gerais da prancha: m, cm ou mm?'}
    mm={key:float(Decimal(t)*FACTOR[unit]) for key,_,t,_,_ in records}
    if not all(80<=x<=10000 for x in mm.values()):
        return None
    return {'mm':mm,'evidence':evidence,'unread_views':unread,'unit':unit,'question':None}


def reference_entries(report,unit=None):
    from caption_modules import draft
    if report['mm']:
        vals=report['mm']
    else:
        if unit not in FACTOR:
            return []
        vals={r['axis']:float(Decimal(r['printed'])*FACTOR[unit]) for r in report['evidence']}
    if set(vals)!={'largura','altura','profundidade'} or not all(80<=n<=10000 for n in vals.values()):
        return []
    xyz=(vals['largura'],vals['altura'],vals['profundidade'])
    d=draft('armario',xyz,'lap')
    if not d:
        return []
    items=[{'label':'Armário - volume externo','focus':None,'draft':d,
             'status':'Volume externo conferido na planta, frente e corte',
             'note':f'Cotas gerais: {xyz[0]:g} × {xyz[1]:g} × {xyz[2]:g} mm (L × A × P). '
                    'Somente o volume externo; peças, portas, chanfro e ferragens não foram modelados.'}]
    if (shelf:=report.get('shelf')) and shelf['depth_mm']<xyz[2]:
        z=shelf.get('vertical_position') if (report.get('unit') or unit)=='m' else None
        if z:
            shelf={**shelf,'checked_height_mm':z['z_mm']}
        else:
            shelf={k:v for k,v in shelf.items() if k!='vertical_position'}
        items.append({'label':'Prateleira removível - falta largura','focus':shelf['focus'],
                      'draft':None,'shelf':shelf,'cabinet_extents':(xyz[2],xyz[0],xyz[1]),
                      'note':f"Detalhe {shelf['detail']}: profundidade {shelf['depth_mm']:g} mm, "
                             f"espessura {shelf['thickness_mm']:g} mm. Informe a largura da peça, não a largura do vão."
                             +(f" Face inferior a {z['z_mm']:g} mm da base, conferida nos cortes." if z else ''),
                      'status':'Prateleira localizada. Falta a largura da própria peça.'})
    if report.get('sliding_panels'):
        from cabinet_sliding_panels import entries
        items.extend(entries(report['sliding_panels'],report.get('unit') or unit,xyz[0],xyz[1]))
    return items
