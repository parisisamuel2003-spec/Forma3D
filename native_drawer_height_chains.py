"""Review-only vertical cota chains tied to titled native drawer views."""
from collections import defaultdict
from decimal import Decimal
import re

import fitz
from labelled_dimensions import normalized

HEAD = re.compile(r'gaveteiro\s*[-\u2013\u2014]\s*(frente|corte(?:\s+[a-z][0-9]*)?)\Z')
VALUE = re.compile(r'[0-9]{1,3}[,.][0-9]{1,3}\Z')


def _labels(page):
    out=[]
    for block in page.get_text('dict')['blocks']:
        for line in block.get('lines',()):
            text=''.join(span['text'] for span in line['spans']).strip()
            out.append((text,fitz.Rect(line['bbox']),line['dir']))
    return out


def _scopes(page, rows):
    markers={}
    for text,box,(dx,dy) in rows:
        if dx<.98 or abs(dy)>.04 or not (tag:=HEAD.fullmatch(normalized(text))):
            continue
        kind='frente' if tag[1]=='frente' else 'corte'
        if kind in markers:
            return {}
        markers[kind]=(text,box)
    if set(markers)!={'frente','corte'}:
        return {}
    _,a=markers['frente']
    _,b=markers['corte']
    pitch=b.x0-a.x0
    if not (.06*page.rect.width<pitch<.30*page.rect.width and abs(a.y0-b.y0)<pitch*.06
            and all(.38*pitch<r.width<.85*pitch for r in (a,b))):
        return {}
    result={}
    for key,(title,box) in markers.items():
        scope=fitz.Rect(box.x0-.105*pitch,box.y0-.87*pitch,
                        box.x0+.93*pitch,box.y0-.005*pitch)&page.rect
        # Other captions at the left/right must not share the selected zone.
        if scope.width<.9*pitch or scope.height<.80*pitch:
            return {}
        result[key]=(title,scope)
    return result


def _rails(paths, text, scope):
    seg=set()
    ticks=defaultdict(list)
    guides=[]
    for path in paths:
        color=path['color']
        if not color or max(color)>.12:
            continue
        for item in path['items']:
            if item[0]!='l':
                continue
            a,b=item[1:]
            if a not in scope or b not in scope:
                continue
            dx=b.x-a.x;dy=b.y-a.y
            if abs(dx)<.045 and abs(dy)>scope.height*.045:
                seg.add((round(a.x,2),*sorted((round(a.y,2),round(b.y,2)))))
            if 1.2<abs(dx)<6 and .79<abs(dy/dx)<1.23:
                ticks[(round(a.x,2),round(a.y,2))].append(dx)
                ticks[(round(b.x,2),round(b.y,2))].append(-dx)
            if abs(dy)<.06 and abs(dx)>2.5:
                guides.append((round(a.y,2),*sorted((a.x,b.x))))
    numbers=[]
    for raw,box,(dx,dy) in text:
        if abs(dx)<.04 and abs(dy)>.98 and VALUE.fullmatch(raw) and box in scope:
            numbers.append((box,(box.x0+box.x1)/2,(box.y0+box.y1)/2,raw))
    out=defaultdict(list)
    for x,y0,y1 in sorted(seg):
        def marked(y):
            angles=ticks.get((x,y),())
            return angles and min(angles)<0<max(angles)
        if not all(map(marked,(y0,y1))):
            continue
        near=[(box,tx,raw) for box,tx,ty,raw in numbers
              if 1.2<abs(tx-x)<max(14.,scope.width*.039) and abs(ty-(y1+y0)/2)<max(2.,scope.height*.006)]
        if len(near)!=1:
            continue
        box,tx,raw=near[0]
        # A measured interval must extend from both ticks toward the drawing,
        # on the same side. A decorative pair of slashes is not sufficient.
        signs=[]
        for y in (y0,y1):
            here=set()
            for gy,u,v in guides:
                if abs(gy-y)>.17 or not u-3.8<x<v+3.8:
                    continue
                if x-u>6:
                    here.add(-1)
                if v-x>6:
                    here.add(1)
            signs.append(here)
        if len(signs[0]&signs[1])!=1:
            continue
        side=(signs[0]&signs[1]).pop()
        out[x].append((y0,y1,raw,box,side,-1 if tx<x else 1))
    return out


def _multi(spines,scope):
    found=[]
    for x,seq in spines.items():
        seq=sorted(seq,key=lambda row:row[0])
        if not 3<=len(seq)<=8 or len({(r[4],r[5]) for r in seq})!=1:
            continue
        lengths=[b-a for a,b,*_ in seq]
        gaps=[n[0]-p[1] for p,n in zip(seq,seq[1:])]
        if not all(2.<g<min(lengths)*.64 for g in gaps):
            continue
        if max(gaps)>min(gaps)*2 or seq[-1][1]-seq[0][0]<scope.height*.38:
            continue
        if any(Decimal(r[2].replace(',','.'))<=0 for r in seq):
            continue
        # Identify a rail by vector layout and native printed labels, not by
        # assumed model scale and never by computing lengths from PDF pixels.
        found.append((x,seq))
    return found[0] if len(found)==1 else None


def extract(page):
    if page.rotation or 'gaveteiro' not in normalized(page.get_text()):
        return []
    rows=_labels(page)
    scopes=_scopes(page,rows)
    if not scopes:
        return []
    paths=page.get_drawings()
    evidence=[]
    for key,(title,scope) in scopes.items():
        reading=_multi(_rails(paths,rows,scope),scope)
        if not reading:
            return []
        x,chain=reading
        box=fitz.Rect(x-2,chain[0][0]-3,x+2,chain[-1][1]+3)
        for _,_,_,glyph,*_ in chain:
            box|=glyph
        bounds=tuple(v/d for v,d in zip(box,(page.rect.width,page.rect.height)*2))
        evidence.append({'view':key,'title':title,'printed':tuple(t[2] for t in chain),
                         'focus':bounds,'segment_count':len(chain)})
    if len({v['segment_count'] for v in evidence})!=1:
        return []
    return sorted(evidence,key=lambda x:x['view']!='frente')


def entries(records):
    result=[]
    for row in records:
        printout=' / '.join(row['printed'])
        reading=f'Cotas verticais impressas de cima para baixo: {printout}.'
        if row['view']=='frente':
            note=reading+' Para modelar uma frente, confirme a unidade e envie a largura e a espessura da chapa identificada. N\u00e3o use a largura do v\u00e3o nem a altura do corte como medida da frente. Se houver cava ou perfil no puxador, envie o detalhe cotado.'
        else:
            note=reading+' Estas cotas pertencem ao corte, n\u00e3o \u00e0s frentes. Para montar, faltam v\u00ednculos entre as pe\u00e7as, suas posi\u00e7\u00f5es cotadas e a confirma\u00e7\u00e3o da unidade.'
        result.append({'label':row['title']+' (cotas verticais)','focus':row['focus'],'draft':None,
                       'orthographic_height_chain':row,'diagnostic':True,
                       'status':'Cotas lidas; nenhuma pe\u00e7a pronta para exportar.','note':note})
    return result

