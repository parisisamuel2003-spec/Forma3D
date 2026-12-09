"""Read explicit board measurements from bounded rows in a native PDF parts list."""
import re
from collections import defaultdict
from statistics import median

from labelled_dimensions import normalized

TITLE = re.compile(r'\b(?:lista|listagem|rela[cç][aã]o)\s+de\s+pe[cç]as\b')
NUMBER = re.compile(r'\d{1,4}(?:[.,]\d{1,2})?\Z')
UNIT = re.compile(r'(?:medidas em|dimensoes\s*\(?)\s*(?:mm|milimetros)\b')
VALID_NAME = re.compile(
    r'(?:base|tampo|porta|lateral|divisao|divisoria|prateleira|painel|fundo|costas?)'
    r'(?: (?:direit[ao]|esquerd[ao]|central|inferior|superior|maior|menor|removivel|'
    r'movel|fix[ao]|maleiro|gaveta|grande|pequen[ao]|lateral|do|da|de|frontal|traseir[ao]))*\Z')
HEADERS = ('descricao', 'comprimento', 'largura', 'espessura')
STOP = re.compile(r'\b(?:lista|listagem|relacao)\s+de\s+ferragens\b')


def _word(raw):
    x0,y0,x1,y1,text,*_ = raw
    return ((x0+x1)/2, (y0+y1)/2, x0, y0, x1, y1, text, normalized(text))


def _cell(rows, y, x0, x1, tol):
    return sorted((w for w in rows if abs(w[1]-y)<=tol and x0<=w[0]<x1), key=lambda w:w[0])


def _focus(page, row):
    import fitz
    a,b=min(w[2] for w in row),min(w[3] for w in row)
    c,d=max(w[4] for w in row),max(w[5] for w in row)
    box=(fitz.Rect(a,b,c,d)*page.rotation_matrix) & page.rect
    if box.is_empty:
        return None
    return (box.x0/page.rect.width,box.y0/page.rect.height,
            box.x1/page.rect.width,box.y1/page.rect.height)


def extract(page, text):
    s=normalized(text)
    if not TITLE.search(s) or not UNIT.search(s) or re.search(
            r'(?:medidas em|dimensoes\s*\(?)\s*(?:cm|m|centimetros|metros)\b', s):
        return []
    words=[_word(r) for r in page.get_text('words')]
    if not 30<=len(words)<=3500:
        return []
    heads={k:[w for w in words if w[7]==k] for k in HEADERS}
    found=defaultdict(list)
    for length in heads['comprimento']:
        # Anchor on the actual labels in the drawing, not sorted text order.
        def match(k, before):
            return [w for w in heads[k] if abs(w[1]-length[1])<=20
                    and (w[0]<length[0] if before else w[0]>length[0])]
        left=match('descricao',True)
        width=match('largura',False)
        thick=match('espessura',False)
        if not (left and width and thick):
            continue
        label=max(left,key=lambda w:w[0]); width=min(width,key=lambda w:w[0])
        thick=min(thick,key=lambda w:w[0])
        if not (length[0]<width[0]<thick[0] and thick[0]-length[0]<=.35*page.rect.height+.20*page.rect.width):
            continue
        if max(abs(w[1]-length[1]) for w in (width,thick))>5:
            continue
        dx=width[0]-length[0]; ex=thick[0]-width[0]
        if not 10<=min(dx,ex)<=120 or not .45<=ex/dx<=2.2:
            continue
        name_left=max(label[0]-(length[0]-label[0])*.78,0)
        previous=[w for w in words if w[0]<label[0] and abs(w[1]-label[1])<=8
                  and w[7].strip('.') in ('quant','qtde','qtd','quantidade','codigo')]
        if previous:
            name_left=max(name_left,max(w[4]+2 for w in previous))
        # Use a narrow dimension band. Quantity or hardware columns must not leak in.
        bounds=(length[0]-dx*.47,(length[0]+width[0])/2,
                (width[0]+thick[0])/2,thick[0]+ex*.38)
        header_bottom=max(w[5] for w in (label,length,width,thick))
        end=page.mediabox.height
        for _,_,_,y0,_,_,_,n in words:
            if y0>header_bottom and n=='ferragens':
                # Confirm a ferragens heading only when the neighboring words match.
                line=' '.join(w[7] for w in sorted(words,key=lambda w:w[0])
                              if abs(w[3]-y0)<2.5)
                if STOP.search(line):
                    end=min(end,y0)
        body=[w for w in words if header_bottom<=w[3]<end]
        for a in body:
            if not(bounds[0]<=a[0]<bounds[1]) or not NUMBER.fullmatch(a[6]):
                continue
            tol=max(1.3,min(4.2,(a[5]-a[3])*.43))
            dims=[_cell(body,a[1],x0,x1,tol) for x0,x1 in zip(bounds,bounds[1:])]
            if any(len(d)!=1 or not NUMBER.fullmatch(d[0][6]) for d in dims):
                continue
            name=_cell(body,a[1],name_left,bounds[0],tol)
            raw=' '.join(w[6] for w in name)
            key=normalized(raw)
            if not VALID_NAME.fullmatch(key):
                continue
            xyz=tuple(float(v[0][6].replace(',','.')) for v in dims)
            if not (25<=min(xyz[:2])<=max(xyz[:2])<=6000 and 2<=xyz[2]<=80 and min(xyz[:2])>=2*xyz[2]):
                continue
            row=name+[d[0] for d in dims]
            focus=_focus(page,row)
            if focus:
                found[key].append((raw,xyz,focus))
    # Ignore dimensions from ambiguous repeated captions; do not pick a variant.
    safe=[rows[0] for rows in found.values() if len({row[1] for row in rows})==1]
    return safe if 2<=len(safe)<=48 else []


def entries(page,text):
    answer=[]
    for i,(name,dims,focus) in enumerate(extract(page,text),1):
        caption=' × '.join(f'{n:g}' for n in dims)
        model={'unit':'mm','overall_mm':list(dims),'pieces':[
            {'name':name,'shape':'box','origin_mm':[0,0,0],'size_mm':list(dims)}],
            'questions':[],'warnings':[]}
        answer.append({'label':f'{name} ({caption} mm)','focus':focus,
            'draft':{'kind':'partial','native_reference_volume':'chapa','reference_section':i,'model':model},
            'status':'Dimensões da chapa lidas na lista de peças',
            'note':f'Comprimento × largura × espessura: {caption} mm. Só a chapa isolada para revisão; sem furação, recortes, quantidade ou montagem.'})
    return answer
