"""Cross-check explicitly specified drawer-front blank dimensions against detail rails."""
from collections import Counter
from decimal import Decimal
from math import hypot
import re

import fitz
import native_drawer_nominal_z
from labelled_dimensions import normalized
from native_drawer_height_chains import _labels

TITLE = re.compile(r'^(?:\d{1,2}\)\s*)?frentes?\s+(?:das?\s+|de\s+)?gavetas?\s*:\s*',re.M)
NEXT = re.compile(r'^\s*\d{1,2}\)\s*',re.M)
KEY = re.compile(r'^[a-z]{2,8}[-]?\d{3,10}$')
PRODUCT = re.compile(r'^produto\s+([a-z]{2,8}[-]?\d{3,10})\s*$',re.M)
NUMBER = r'\d{1,4}(?:[.,]\d{1,2})?'
MEASURE = fr'({NUMBER})\s*(mm|cm)'
BOARD = re.compile(fr'{MEASURE}\s+comprimento\s*x\s*{MEASURE}\s+(?:largura|altura)\s*x\s*{MEASURE}\s+espessura')
COUNT = re.compile(r'(?:um|uma|dois|duas|tres|quatro|cinco|seis|sete|oito|nove)\s*\(\s*(\d{1,2})\s*\)')
WORD_COUNT={k:n for k,n in zip(('um','uma','dois','duas','tres','quatro','cinco','seis','sete','oito','nove'),
                               (1,1,2,2,3,4,5,6,7,8,9))}
DETAIL = re.compile(r'frentes?\s+(?:das?\s+|de\s+)?gavetas?')
QTY = re.compile(r'(\d{1,2})\s+pecas?')
THICK = re.compile(fr'espessura\s+{MEASURE}')
FIGURE = re.compile(fr'{NUMBER}\Z')
PROFILE = re.compile(fr'\bfrentes?\s+(?:das?\s+|de\s+)?gavetas?\s+com\s+angulos\b.{{0,140}}?espessura\s+{MEASURE}\b')


def _mm(raw,unit):
    return Decimal(raw.replace(',','.'))*(10 if unit=='cm' else 1)


def _spec(page):
    text=normalized(page.get_text())
    matches=list(TITLE.finditer(text))
    if len(matches)!=1 or page.rotation:
        return None
    start=matches[0].end()
    following=NEXT.search(text,start)
    b=text[start: following.start() if following else start+500]
    # The service/hardware text elsewhere in the numbered paragraph is not
    # part of the dimensions. Restrict to the leading specification clause.
    b=' '.join(b.split())
    first=re.search(r'\bfabricad[ao]s?\b',b)
    if not first:
        return None
    b=b[:first.start()].strip().rstrip(',;.')
    pieces={}
    parts=re.split(r'\s+e\s+',b)
    for chunk in parts:
        num=None
        prefix=COUNT.match(chunk)
        if prefix:
            word=chunk.split('(')[0].strip()
            num=int(prefix[1])
            if WORD_COUNT[word]!=num:
                return None
            chunk=chunk[prefix.end():].strip()
        m=BOARD.fullmatch(chunk)
        if not m or (num is None and len(parts)!=1):
            return None
        dims=tuple(_mm(*m.groups()[i:i+2]) for i in (0,2,4))
        if dims in pieces or not (100<=dims[0]<=1800 and 40<=dims[1]<=1000 and 6<=dims[2]<=50):
            return None
        pieces[dims]=num
    focuses=[box for row,box,(dx,_) in _labels(page) if dx>.9 and TITLE.match(normalized(row))]
    if len(focuses)!=1:
        return None
    focus=tuple(v/n for v,n in zip(focuses[0],(page.rect.width,page.rect.height)*2))
    return pieces,focus


def _details(page):
    if page.rotation:
        return []
    rows=_labels(page)
    anchors=[]
    for t,box,(dx,dy) in rows:
        if dx<.98 or abs(dy)>.04 or not DETAIL.fullmatch(normalized(t)):
            continue
        nearby=[(normalized(a),r) for a,r,(d,_) in rows if d>.98
                and abs(r.x0-box.x0)<1.8 and 4<r.y0-box.y0<33]
        counts=[(int(m[1]),r) for a,r in nearby if (m:=QTY.fullmatch(a))]
        thicks=[(_mm(*m.groups()),r,m[2]) for a,r in nearby if (m:=THICK.fullmatch(a))]
        if len(counts)==len(thicks)==1 and counts[0][1].y0<thicks[0][1].y0:
            anchors.append((box,counts[0][0],thicks[0][0],thicks[0][2]))
    return anchors


def _figure_labels(page):
    # MuPDF may merge a short 1 cm allowance into the same rotated line.
    # Only split separately positioned native spans separated by whitespace.
    for block in page.get_text('dict')['blocks']:
        for line in block.get('lines',()):
            spans=line['spans']
            raw=''.join(s['text'] for s in spans).strip()
            if FIGURE.fullmatch(raw):
                yield raw,fitz.Rect(line['bbox']),line['dir']
            elif any(not x['text'].strip() for x in spans) and all(
                    not x['text'].strip() or FIGURE.fullmatch(x['text'].strip()) for x in spans):
                for span in spans:
                    t=span['text'].strip()
                    if t:
                        yield t,fitz.Rect(span['bbox']),line['dir']


def _rails(page):
    segments=set()
    for d in page.get_drawings():
        if not d['color'] or max(d['color'])>.15:
            continue
        for kind,*pp in d['items']:
            if kind!='l':
                continue
            a,b=sorted(tuple(round(x,3) for x in p) for p in pp)
            dx=b[0]-a[0];dy=b[1]-a[1];span=hypot(dx,dy)
            if span>1.8:
                segments.add((a,b,span,dx/span,dy/span))
    ticks=[s for s in segments if 2<s[2]<12]
    rails=[s for s in segments if s[2]>19]
    result=[]
    for s,box,(nx,ny) in _figure_labels(page):
        cx=(box.x0+box.x1)/2; cy=(box.y0+box.y1)/2
        def tick(pt,u,v):
            return any(abs(t*u+w*v)<.77 and abs((a[0]+b[0])/2-pt[0])<.56
                       and abs((a[1]+b[1])/2-pt[1])<.56 for a,b,_,t,w in ticks)
        found=[]
        for a,b,span,u,v in rails:
            if abs(u*nx+v*ny)<.985:continue
            x=cx-(a[0]+b[0])/2;y=cy-(a[1]+b[1])/2
            if abs(x*u+y*v)>=5 or not 1<abs(x*v-y*u)<10:
                continue
            if tick(a,u,v) and tick(b,u,v):
                found.append((a,b,span,u,v))
        if len(found)==1:
            result.append((s,box,found[0]))
    return result


def _linked_details(page, notes):
    rulers=_rails(page)
    # A sloped top dimension and a vertical dimension both terminate next to
    # the same upper-left corner. Only this identifies the two outside rails;
    # small rails along the pull are not interchangeable with the full length.
    pairs=[]
    for lw,lb,(a,b,span,u,v) in rulers:
        if not (u>.60 and -.72<v<-.20):
            continue
        for hw,hb,(c,d,h,uu,vv) in rulers:
            if not (abs(uu)<.025 and abs(vv)>.985):
                continue
            top=min((c,d),key=lambda t:t[1])
            if not (0<a[0]-top[0]<10 and 1<top[1]-a[1]<14 and hypot(a[0]-top[0],a[1]-top[1])<=span*.16):
                continue
            pairs.append((lw,hw,lb,hb,a,span))
    out={}
    for title,qty,depth,unit in notes:
        found=[p for p in pairs if abs(p[4][0]-(title.x0+title.x1)/2)<p[5]*.66
               and 14<p[4][1]-title.y0<p[5]*.66 and p[2].x0>title.x0-5]
        if len(found)!=1 or not 1<=qty<=12:
            return None
        l,h,_,_,a,_=found[0]
        dims=(_mm(l,unit),_mm(h,unit),depth)
        if dims in out:
            return None
        out[dims]=qty
    return out


def _outside_front(page):
    if page.rotation:
        return None
    heads=[(word,b) for word,b,(dx,_) in _labels(page) if dx>.98 and
           normalized(word) in ('vista frontal','vista frontal - interna','vista interna')]
    front=[b for title,b in heads if normalized(title)=='vista frontal']
    if len(front)!=1:
        return None
    a=front[0]
    paired=[b for title,b in heads if normalized(title)!='vista frontal'
            and b.x0>a.x1+12 and abs(b.y0-a.y0)<.10*page.rect.height]
    if len(paired)!=1:
        return None
    pitch=paired[0].x0-a.x0
    if not .25*page.rect.width<pitch<.75*page.rect.width:
        return None
    return fitz.Rect(a.x0-.10*pitch, max(0,a.y0-.75*pitch),
                     a.x0+.85*pitch,a.y0-2.)&page.rect


def _front_height_chain(page, frame, expected):
    spines={}
    for raw,box,(a,b,span,u,v) in _rails(page):
        if abs(u)>.025 or box not in frame or fitz.Point(a) not in frame or fitz.Point(b) not in frame:
            continue
        x=round(a[0],2)
        lo,hi=sorted((a[1],b[1]))
        spines.setdefault(x,[]).append((lo,hi,raw))
    count=sum(expected.values())
    matches=[]
    for x,seq in spines.items():
        seq=sorted(seq)
        for i in range(len(seq)-count+1):
            chain=seq[i:i+count]
            if not all(abs(a[1]-b[0])<.22 for a,b in zip(chain,chain[1:])):
                continue
            if sum(b-a for a,b,_ in chain)<frame.height*.30:
                continue
            group=Counter(Decimal(val.replace(',','.')) for _,_,val in chain)
            matches.append((group,x,chain))
    if len(matches)==1 and matches[0][0]==expected:
        return matches[0][1:]
    return None


def _code(page):
    return PRODUCT.findall(normalized(page.get_text()))


def extract(page):
    """Require matching product identity, part group, dimensions and quantities."""
    source=_spec(page)
    doc=page.parent
    if not source or not doc:
        return []
    dims,focus=source
    if len(dims)>4:
        return []
    identity=None
    for i in range(page.number,max(-1,page.number-3),-1):
        codes=_code(doc[i])
        if codes:
            if len(codes)!=1 or 'gaveteiro' not in normalized(doc[i].get_text()):
                return []
            identity=codes[0]
            break
    if not identity:
        return []
    proofs=[]
    outside=[]
    for i in range(page.number+1,min(len(doc),page.number+6)):
        sheet=doc[i]
        if _code(sheet):
            break
        text=normalized(sheet.get_text())
        ids=[x.strip() for x in text.splitlines() if KEY.fullmatch(x.strip())]
        if not re.search(r'(?m)^codigo\s*:\s*$',text):
            continue
        frame=_outside_front(sheet)
        if frame is not None:
            if ids!=[identity]:
                return []
            outside.append((sheet,frame))
        if ids!=[identity]:
            continue
        notes=_details(sheet)
        if notes:
            profiles=PROFILE.findall(' '.join(text.split()))
            if len(profiles)!=1 or any(p[2]!=_mm(*profiles[0]) or p[3]!=profiles[0][1] for p in notes):
                return []
            evidence=_linked_details(sheet,notes)
            if not evidence or evidence.keys()!=dims.keys() or any(n not in (None,evidence[xyz]) for xyz,n in dims.items()):
                return []
            proofs.append((evidence,profiles[0][1]))
    if len(proofs)!=1 or len(outside)!=1:
        return []
    proof,profile_unit=proofs[0]
    factor=10 if profile_unit=='cm' else 1
    expected=Counter()
    for (_w,h,_t),qty in proof.items():
        expected[h/factor]+=qty
    front_page,frame=outside[0]
    chain=_front_height_chain(front_page,frame,expected)
    if not chain:
        return []
    nominal=None
    if len({xyz[1] for xyz in proof})==len(proof):
        try:
            nominal=native_drawer_nominal_z.read(front_page,frame,_rails(front_page),
                _figure_labels(front_page),chain,factor)
        except (ValueError,RuntimeError,TypeError):
            pass  # A supplemental elevation proof cannot invalidate checked blanks.
    output=[]
    for xyz,qty in sorted(proof.items()):
        dims_mm=tuple(float(x) for x in xyz)
        row={'dims_mm':dims_mm,'quantity':qty,'focus':focus}
        if nominal and len(positions:=nominal['by_height'].get(dims_mm[1],()))==qty:
            row['nominal_z_mm']=positions
            row['body_height_mm']=nominal['body_mm']
        output.append(row)
    return output


def diagnostic(page):
    if page.rotation:
        return []
    src=normalized(page.get_text())
    labels=[b for t,b,(dx,_) in _labels(page) if dx>.98 and TITLE.match(normalized(t))]
    if not labels or not any(re.search(r'comprimento\b.{0,160}espessura', ' '.join(src[m.end():m.end()+360].split()))
                             for m in TITLE.finditer(src)):
        return []
    box=labels[0]
    focus=tuple(v/n for v,n in zip(box,(page.rect.width,page.rect.height)*2))
    return [{'label':'Frentes de gaveta - evid\u00eancia insuficiente','focus':focus,
             'draft':None,'diagnostic':True,
             'status':'N\u00e3o foi poss\u00edvel cruzar as frentes nas vistas do mesmo produto.',
             'note':'Confirme que a ficha, a frente e o detalhe cotado t\u00eam o mesmo c\u00f3digo, as mesmas alturas e quantidades, al\u00e9m da unidade e da espessura. Nenhum SKP foi liberado.'}]


def entries(rows):
    result=[]
    for i,row in enumerate(rows,1):
        w,h,t=row['dims_mm']
        qty=row['quantity']
        axes=[w,t,h]
        model={'unit':'mm','overall_mm':axes,'questions':[],'warnings':[],
               'pieces':[{'name':f'Frente bruta {i} para revisao','shape':'box',
                          'origin_mm':[0,0,0],'size_mm':axes}]}
        suffix=' A posi\xe7\xe3o vertical n\xe3o p\xf4de ser confirmada pela cadeia de cotas.'
        if 'nominal_z_mm' in row:
            zz=' / '.join(f'{n:g}' for n in row['nominal_z_mm'])
            body=row['body_height_mm']
            suffix=(f' Cotas verticais nominais da face inferior: {zz} mm acima da base do corpo '
                    f'({body:g} mm de altura, sem os rod\xedzios), lidas na vista frontal. '
                    'O SKP avulso n\xe3o usa essas cotas de posi\xe7\xe3o. X e Y n\xe3o foram confirmados.')
        result.append({'label':f'Frente bruta {i} ({w:g} x {h:g} x {t:g} mm)',
                       'focus':row['focus'],'draft':{'kind':'partial','native_reference_volume':'chapa',
                                                     'reference_section':i,'model':model},
                       'status':'Dimens\u00f5es da chapa conferidas na especifica\u00e7\u00e3o, no detalhe e na vista frontal.',
                       'note':f'Quantidade no documento: {qty}. Espessura {t:g} mm. '
                              'Salva uma chapa bruta para revis\u00e3o, sem fura\u00e7\u00e3o, '
                              'usinagem, perfil, puxador ou posi\u00e7\u00e3o no m\u00f3vel.'+suffix})
    return result

