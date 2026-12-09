"""Review rectangular blanks from named view/profile pairs on vector PDF sheets."""
import re
from labelled_dimensions import normalized


def near(a,b,tol=1.0):
    return abs(a-b)<=tol


def extract(page):
    # PyMuPDF gives drawing and text coordinates before page metadata rotation.
    if page.get_images() or not re.search(r'medidas em milimetros|cotas em (?:mm|milimetros)',normalized(page.get_text())):
        return []
    labels=[]; numbers=[]
    for block in page.get_text('dict',flags=0)['blocks']:
        for row in block.get('lines',[]):
            raw=''.join(s['text'] for s in row['spans']).strip()
            txt=normalized(raw)
            x0,y0,x1,y1=row['bbox']; x=(x0+x1)/2; y=(y0+y1)/2
            if re.fullmatch(r'\d{1,4}(?:[.,]\d{1,2})?',txt):
                numbers.append((float(txt.replace(',','.')),x,y,int(abs(row['dir'][1])>.99)))
            if txt in ('vista','perfil','peca superior','peca inferior','tampo','fundo da gaveta'):
                labels.append((txt,x,y))
    titles=sorted([(y,s) for s,x,y in labels if s not in ('vista','perfil')])
    if not titles or len(titles)>5:
        return []
    horizontal=set();vertical=set()
    for path in page.get_drawings():
        for item in path['items']:
            if item[0]=='l':
                (a,b)=item[1:]
                x0,y0=a;x1,y1=b
                if near(y0,y1,.12) and abs(x0-x1)>=2:
                    horizontal.add((min(x0,x1),max(x0,x1),(y0+y1)/2))
                if near(x0,x1,.12) and abs(y0-y1)>=2:
                    vertical.add((min(y0,y1),max(y0,y1),(x0+x1)/2))
            elif item[0]=='re':
                x0,y0,x1,y1=item[1]
                horizontal.update(((x0,x1,y0),(x0,x1,y1)))
                vertical.update(((y0,y1,x0),(y0,y1,x1)))
    if len(horizontal)>2000 or len(vertical)>2000:
        return []
    def boxes(label_x,label_y,profile=False):
        hs=[(a,b,c) for a,b,c in sorted(horizontal) if (2<=b-a<=25 if profile else b-a>=30)
            and a-4<=label_x<=b+36 and c<label_y]
        rs=[]
        for x0,x1,y1 in hs:
            if not 2<=label_y-y1<=58:
                continue
            for a,b,y0 in hs:
                if y1-y0<30 or not near(a,x0) or not near(b,x1):
                    continue
                if not all(any(near(x,c) and near(y0,lo) and near(y1,hi) for lo,hi,c in vertical)
                           for x in (x0,x1)):
                    continue
                r=(x0,y0,x1,y1)
                if not any(all(near(a,b) for a,b in zip(r,z)) for z in rs):
                    rs.append(r)
        return rs
    def dimension(r, axis, fine=False):
        lo,hi,lower,upper=(r[0],r[2],r[1],r[3]) if axis==0 else (r[1],r[3],r[0],r[2])
        rails=horizontal if axis==0 else vertical
        cross=vertical if axis==0 else horizontal
        values=set()
        for a,b,fixed in rails:
            if not (near(lo,a,3.2) and near(hi,b,3.2) and 4<=max(lower-fixed,fixed-upper)<=58):
                continue
            # Rails may stop at circular marks. Each has a real extension to
            # the same edge of the outline, not just adjacent page numerals.
            edge=lower if fixed<lower else upper
            if not all(any(near(c,endpoint,3.2) and
                       (p<=min(fixed,edge)+4 and q>=max(fixed,edge)-4) and q-p>4
                       for p,q,c in cross) for endpoint in (lo,hi)):
                continue
            for value,x,y,orientation in numbers:
                along,across=(x,y) if axis==0 else (y,x)
                if orientation==axis and abs(across-fixed)<=8 and abs(along-(lo+hi)/2)<=((16 if fine else (hi-lo)*.22)):
                    if 1<=value<=5000:
                        values.add(value)
        return next(iter(values)) if len(values)==1 else None
    answer=[]
    last=-1
    for y,name in titles:
        face=[(x,b) for tag,x,b in labels if tag=='vista' and last<b<y]
        prof=[(x,b) for tag,x,b in labels if tag=='perfil' and last<b<y]
        if len(face)!=1 or len(prof)!=1 or not near(face[0][1],prof[0][1],20):
            return []
        fs=boxes(*face[0]); ps=boxes(*prof[0],profile=True)
        if len(fs)!=1 or len(ps)!=1: return []
        r,q=fs[0],ps[0]
        if not ((r[2]+10<q[0] or q[2]+10<r[0]) and near(r[1],q[1],2) and near(r[3],q[3],2)):
            return []
        dims=(dimension(r,0),dimension(r,1),dimension(q,0,True))
        if not all(dims) or not 3<=dims[2]<=80 or min(dims[:2])<2*dims[2]:
            return []
        # Only a rejection check; never use paper scale to create a number.
        scales=[span/dim for span,dim in zip((r[2]-r[0],r[3]-r[1],q[2]-q[0]),dims)]
        if max(scales[:2])>min(scales[:2])*1.06 or not .74<=scales[2]/scales[0]<=1.26:
            return []
        answer.append((name,dims))
        last=y
    return answer



def entries(page):
    results = []
    for i, (name, dims) in enumerate(extract(page), 1):
        name = {'peca superior': 'Peça superior', 'peca inferior': 'Peça inferior'}.get(name, name.capitalize())
        size = list(dims)
        model = {'unit': 'mm', 'overall_mm': size, 'pieces': [
            {'name': name, 'shape': 'box', 'origin_mm': [0, 0, 0], 'size_mm': size}],
            'questions': [], 'warnings': []}
        results.append({'label': name, 'focus': None, 'draft': {
            'kind': 'partial', 'native_reference_volume': 'chapa', 'reference_section': i,
            'model': model},
            'status': 'Chapa cotada identificada no PDF',
            'note': 'Dimensões gerais verificadas na vista e no perfil. Esta prévia não inclui furos, usinagem, ferragens nem montagem.'})
    return results
