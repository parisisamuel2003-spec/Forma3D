"""Conservative shortcut for simple orthographic cabinet drawings."""
import re
import numpy as np
from PIL import ImageOps
from cabinet import input_fields
from labelled_dimensions import normalized

POSITION=re.compile(r'^(\d{1,4}),(\d{1,4}):\s*(\S.*)$')
NUMBER=r'\d{1,4}(?:[.,]\d{1,2})?'
WITH_UNIT=re.compile(rf'({NUMBER})\s*(mm|cm|m)',re.I)
TWO_PORTAS=re.compile(r'\barmario(?: retangular| reto)? (?:com |de )?(?:2|duas) portas\b')


def _runs(mask):
    cuts=np.flatnonzero(np.diff(np.r_[False,mask,False].astype(np.int8)))
    return [(int(a),int(b)) for a,b in cuts.reshape(-1,2)]


def _rectangles(ink):
    h,w=ink.shape
    rails=[]
    for y in np.flatnonzero(ink.sum(axis=1)>=w*.07):
        for a,b in _runs(ink[y]):
            if b-a<w*.07:
                continue
            if any(y-4<=py<=y and abs(a-pa)<4 and abs(b-pb)<4 for py,pa,pb in rails[-12:]):
                continue
            rails.append((int(y),a,b))
            if len(rails)>95:
                return []
    out=[]
    for i,(top,left,right) in enumerate(rails):
        for bottom,l,r in rails[i+1:]:
            if bottom-top<h*.20 or abs(l-left)>5 or abs(r-right)>5:
                continue
            a=ink[top+5:bottom-5,max(0,left-5):left+6].any(axis=1)
            b=ink[top+5:bottom-5,right-6:min(w,right+5)].any(axis=1)
            if a.mean()>=.98 and b.mean()>=.98:
                out.append((left,top,right,bottom))
    return [p for p in out if not any(
        q!=p and q[0]<=p[0] and q[1]<=p[1] and q[2]>=p[2] and q[3]>=p[3] for q in out)]


def _cotas(ocr,w,h):
    words=[]
    for line in ocr.splitlines():
        m=POSITION.fullmatch(line.strip())
        if m:
            words.append((int(m[1])*w/1000,int(m[2])*h/1000,m[3].strip().lower()))
    out=[]
    for x,y,s in words:
        if m:=WITH_UNIT.fullmatch(s):
            out.append((x,y,m[1]+m[2]))
            continue
        if not re.fullmatch(NUMBER,s):
            continue
        candidates=[(ux-x,unit) for ux,uy,unit in words
                    if unit in ('mm','cm','m') and abs(uy-y)<h*.024 and 0<ux-x<w*.075]
        if len(candidates)==1:
            out.append((x,y,s+candidates[0][1]))
    return out


def read_orthographic_cabinet(image,ocr,*,read_crop=None):
    plain=normalized('\n'.join(line for line in ocr.splitlines() if not POSITION.fullmatch(line.strip())))
    plain=' '.join(plain.split())
    if not (TWO_PORTAS.search(plain) and re.search(r'\bvista frontal\b',plain)
            and re.search(r'\bvista lateral\b',plain) and re.search(r'\bsem gavetas\b',plain)):
        return None
    meaningful=re.sub(r'\bsem gavetas\b','',plain)
    if re.search(r'\b(gavetas?|nichos?|prateleiras?|divisorias?|recortes?|curvas?|assimetr\w+|desiguais|inclinad\w+|basculante|correr)\b',meaningful):
        return None
    work=image.convert('L')
    work.thumbnail((1400,1400))
    w,h=work.size
    if w<550 or h<320:
        return None
    ink=np.asarray(work)<110
    boxes=sorted(_rectangles(ink))
    if len(boxes)!=2:
        return None
    (fx,fy,fr,fb),(sx,sy,sr,sb)=boxes
    fw,fh,dw,dh=fr-fx,fb-fy,sr-sx,sb-sy
    if sx-fr<w*.04 or not .20<dw/fw<.76 or abs(fh-dh)>fh*.07 or abs(fy-sy)>h*.04:
        return None
    def members(x0,y0,x1,y1):
        p=ink[round(y0+(y1-y0)*.12):round(y1-(y1-y0)*.12),
              round(x0+(x1-x0)*.09):round(x1-(x1-x0)*.09)]
        return _runs(p.mean(axis=0)>.88),_runs(p.mean(axis=1)>.77),p.shape[1]
    front,front_horizontal,front_crop=members(fx,fy,fr,fb)
    side,side_horizontal,_=members(sx,sy,sr,sb)
    if (len(front)!=1 or abs(sum(front[0])/2/front_crop-.5)>.045
            or front_horizontal or side or side_horizontal):
        return None
    all_dims=_cotas(ocr,w,h)
    def value(key,where):
        values={s for x,y,s in all_dims if where(x,y)}
        if len(values)!=1:
            return None
        try:
            return input_fields({key:values.pop()})[key]
        except (KeyError,ValueError):
            return None
    width=value('largura_mm',lambda x,y: fx+fw*.18<x<fr-fw*.12 and fb<y<fb+h*.16)
    def height_region(x,y):
        return max(0,fx-w*.19)<x<fx and fy+fh*.12<y<fb-fh*.12
    height=value('altura_mm',height_region)
    if height is None and read_crop and not any(height_region(x,y) for x,y,_ in all_dims):
        # Full-sheet OCR sometimes treats a left-hand height label as part
        # of the outline. Re-read the band without the object or cota rail.
        band=work.crop((max(0,round(fx-w*.19)),round(fy+fh*.12),
                        round(fx-w*.018),round(fb-fh*.12)))
        local='\n'.join(line for line in read_crop(ImageOps.expand(band,border=15,fill=255)).splitlines() if not POSITION.fullmatch(line.strip()))
        tokens={m[1]+m[2] for m in WITH_UNIT.finditer(local)}
        if len(tokens)==1:
            try: height=input_fields({'altura_mm':tokens.pop()})['altura_mm']
            except (KeyError,ValueError): pass
    depth=value('profundidade_mm',lambda x,y: sx<x<sr and sb<y<sb+h*.16)
    if not all((width,height,depth)):
        return None
    if not (.82<(fw/fh)/(width/height)<1.18 and .82<(dw/dh)/(depth/height)<1.18
            and .87<(dw/fw)/(depth/width)<1.13):
        return None
    out={'largura_mm':width,'altura_mm':height,'profundidade_mm':depth,'portas':2}
    matches={m[0]+m[1] for m in re.findall(rf'\bchapas?\s*:\s*({NUMBER})\s*(mm|cm|m)\b',plain)}
    if len(matches)>1:
        return None
    if matches:
        try: out.update(input_fields({'chapa_mm':matches.pop()}))
        except (KeyError,ValueError): return None
    return out


