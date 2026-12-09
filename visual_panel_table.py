"""Read native part rows beneath an independently verified raster header."""
import io
import re
from statistics import median

import fitz
import numpy as np
from PIL import Image, ImageOps

from labelled_dimensions import normalized
from panel_table import NUMBER

CODE = re.compile(r'\d{4,10}\Z')
QTY = re.compile(r'[1-9]\d?\Z')
WEIGHT = re.compile(r'\d{1,4}(?:[.,]\d{1,3})?\Z')
NAME = re.compile(r'[A-Za-z][A-Za-z0-9 .()/-]{1,67}\Z')


def _ruled(page):
    h,v=[],[]
    for d in page.get_drawings():
        color=d['color']
        if not color or max(color)>.30 or d['fill'] is not None:
            continue
        for typ,*points in d['items']:
            if typ!='l':
                continue
            a,b=points
            if abs(a.y-b.y)<.13 and abs(a.x-b.x)>20:
                h.append(((a.y+b.y)/2,*sorted((a.x,b.x))))
            if abs(a.x-b.x)<.13 and abs(a.y-b.y)>40:
                v.append(((a.x+b.x)/2,*sorted((a.y,b.y))))
    return h,v


def _collapse(values, tol):
    groups=[]
    for p in sorted(values):
        if groups and p-groups[-1][-1]<=tol:
            groups[-1].append(p)
        else:
            groups.append([p])
    return [median(g) for g in groups]


def _grid(page):
    h,v=_ruled(page)
    long=sorted(t for t in h if t[2]-t[1]>.48*page.rect.width)
    if len(long)>125:
        return
    for top,left,right in long:
        matching=[t for t in long if t[0]>=top-.005 and abs(t[1]-left)<=1.75 and abs(t[2]-right)<=1.75]
        yy=_collapse([t[0] for t in matching],.17)
        if not 5<=len(yy)<=46:
            continue
        end=yy[-1]
        pitch=median(b-a for a,b in zip(yy[1:],yy[2:]))
        if not 11<=pitch<=40 or not 1.10*pitch<=yy[1]-top<=1.8*pitch:
            continue
        if any(abs((b-a)-pitch)>.11*pitch for a,b in zip(yy[1:],yy[2:])):
            continue
        spine=[(x,a) for x,a,b in v if left+10<x<right-10 and abs(b-end)<1.4
                and top-1<=a<=top+pitch]
        cols=_collapse([x for x,a in spine],.28)
        if len(cols)!=7:
            continue
        cols=[left,*cols,right]
        code,desc,qty,dims,d2,d3,weight=cols[1:-1]
        # The merged units cell ends right on the length/width/thickness group;
        # the two internal rulings start only at its second header row.
        sub=_collapse([y for y,a,b in h if top+3<y<yy[1]-3 and abs(a-dims)<1 and abs(b-weight)<1],.21)
        if len(sub)!=1:
            continue
        mid=sub[0]
        if any(not any(abs(x-pos)<.3 and abs(y-ref)<1.3 for x,y in spine)
               for pos,ref in zip(cols[1:-1],(top,top,top,top,mid,mid,top))):
            continue
        yield cols,yy,mid


def _ocr(page, box, tess, z):
    pix=page.get_pixmap(matrix=fitz.Matrix(z,z),clip=box,alpha=False)
    a=np.asarray(Image.frombytes('RGB',(pix.width,pix.height),pix.samples))
    ink=(a.max(2)<115)&((a.max(2)-a.min(2))<50)
    canvas=Image.fromarray(np.where(ink,0,255).astype('uint8'))
    buf=io.BytesIO()
    ImageOps.expand(canvas,z*4,255).convert('RGB').save(buf,format='PNG')
    with fitz.open('pdf',fitz.Pixmap(buf.getvalue()).pdfocr_tobytes(language='por+eng',tessdata=str(tess))) as d:
        return ' '.join(normalized(d[0].get_text(sort=True)).split())


def _headers(page, xs, ys, mid, tess):
    top,bottom=ys[:2]
    title=fitz.Rect(xs[0]+5,top-(bottom-top)*.9,xs[-1]-5,top-1)
    def header(i,j,y0=top,y1=bottom):
        return fitz.Rect(xs[i]+1.3,y0+1,xs[j]-1.3,y1-.8)
    checks=[
        (title,r'\blista de pecas\b'),
        (header(1,2),r'\bcod(?:igo)?\.?\s+ind(?:ustrial)?\.?$'),
        (header(2,3),r'^descricao$'),
        (header(3,4),r'^(?:qtd|qtde|quantidade)\.?$'),
        (header(4,7,top,mid),r'^dimensoes\s*\(\s*mm\s*\)$'),
        (header(4,5,mid,bottom),r'^comp(?:rimento)?\.?(?:\s*[|])?$'),
        (header(5,6,mid,bottom),r'^larg(?:ura)?\.?(?:\s*[|])?$'),
        (header(6,7,mid,bottom),r'^esp(?:essura)?\.?(?:\s*[|])?$'),
        (header(7,8),r'^peso\s*(?:\(?\s*kg\s*\)?)$'),
    ]
    for box,rx in checks:
        if sum(bool(re.search(rx,_ocr(page,box,tess,z))) for z in (3,4,5))<2:
            return False
    return True


def _rows(page, words, xs, ys):
    codes=set()
    out=[]
    for k,(lo,hi) in enumerate(zip(ys[1:],ys[2:]),1):
        row=[w for w in words if lo+.6<(w[1]+w[3])/2<hi-.6]
        fields=[]
        for i in range(1,8):
            cell=[w for w in row if xs[i]+.6<(w[0]+w[2])/2<xs[i+1]-.6]
            if not cell or any(w[0]<xs[i]-.2 or w[2]>xs[i+1]+.2 or w[1]<lo-.25 or w[3]>hi+.25 for w in cell):
                return []
            if i!=2 and len(cell)!=1:
                return []
            fields.append(' '.join(w[4] for w in sorted(cell,key=lambda w:w[0])).strip())
        code,name,quantity,length,width,thickness,weight=fields
        if (not CODE.fullmatch(code) or code in codes or not NAME.fullmatch(normalized(name))
            or not QTY.fullmatch(quantity) or not all(NUMBER.fullmatch(x) for x in (length,width,thickness))
            or not WEIGHT.fullmatch(weight) or not float(weight.replace(',','.'))>0):
            return []
        dims=tuple(float(s.replace(',','.')) for s in (length,width,thickness))
        if not (25<=min(dims[:2])<=max(dims[:2])<=6000 and 2<=dims[2]<=80 and min(dims[:2])>=2*dims[2]):
            return []
        codes.add(code)
        focus=tuple(n/d for n,d in zip((xs[1],lo,xs[7],hi),(page.rect.width,page.rect.height)*2))
        out.append({'code':code,'name':name,'quantity':int(quantity),'dims_mm':dims,'position':k,'focus':focus})
    return out


def extract(page,tess):
    """A bad row or unverifiable header rejects the complete table."""
    if page.rotation or not all((tess/f'{lang}.traineddata').is_file() for lang in ('eng','por')):
        return []
    words=page.get_text('words',flags=fitz.TEXTFLAGS_WORDS|fitz.TEXT_INHIBIT_SPACES)
    if not 35<=len(words)<=2800 or sum(bool(CODE.fullmatch(w[4])) for w in words)<4:
        return []
    choices=[]
    for xs,ys,mid in _grid(page):
        rows=_rows(page,words,xs,ys)
        if rows and _headers(page,xs,ys,mid,tess):
            choices.append(rows)
    return choices[0] if len(choices)==1 else []


def entries(rows):
    answer=[]
    for row in rows:
        code,name,qty,dims,k=(row[x] for x in ('code','name','quantity','dims_mm','position'))
        caption=' x '.join(f'{n:g}' for n in dims)
        model={'unit':'mm','overall_mm':list(dims),'pieces':[
            {'name':f'{name} (cod. {code})','shape':'box','origin_mm':[0,0,0],'size_mm':list(dims)}],
            'questions':[],'warnings':[]}
        answer.append({'label':f'{name} (cod. {code}) - {caption} mm','focus':row['focus'],
            'draft':{'kind':'partial','native_reference_volume':'chapa','reference_section':k,'model':model},
            'status':'Cotas lidas na linha do c\u00f3digo industrial',
            'note':f'Quantidade na lista: {qty}. Medidas em mm. Chapa avulsa, sem fura\u00e7\u00e3o ou recorte; n\u00e3o foi ligada \u00e0 vista explodida nem posicionada.'})
    return answer

