"""Read labelled imperial stock tables from raster references for review only."""
from collections import Counter
from fractions import Fraction
from io import BytesIO
import re
from statistics import median

import fitz
from PIL import Image, ImageOps

_START = re.compile(r"\bcut(?:ting)?\s+list\b", re.I)
_AXIS = re.compile(r"T(?:H)?[X×]W[X×]L")
_ID = re.compile(r"[A-Z][1-9][0-9]?")
_QTY = re.compile(r"[1-9][0-9]{0,2}")
_NAME = re.compile(r"[A-Za-z][A-Za-z0-9 '’.-]{0,59}")
_DIM = r'((?:[0-9]{1,3}(?:[- ][1-9][0-9]?/[1-9][0-9]?)?|[1-9][0-9]?/[1-9][0-9]?)\s*")'
_DIMS = re.compile(rf"{_DIM}\s*[xX×]\s*{_DIM}\s*[xX×]\s*{_DIM}(?:\s*\(([A-Z])\))?")
_PUNCT = str.maketrans({'″':'"','“':'"','”':'"','⁄':'/','∕':'/','‑':'-','–':'-'})


def interested(ocr):
    """Cheap probe on OCR the app already ran. Do not use a title alone."""
    if not isinstance(ocr,str):
        return False
    upper=ocr.upper()
    return bool(_START.search(ocr) and "MATERIAL" in upper and "PART" in upper and "QTY" in upper)


# A damaged QTY label can trigger a second look, never accept a row. Both
# positional readings still require the printed QTY column and TH x W x L.
_HEADER_HINT = re.compile(
    r"\bPART NAME (?:[A-Z0-9.]{1,8} ){0,2}MATERIAL T(?:H)? *[X×] *W *[X×] *L\b"
)


def header_hint(ocr):
    """Check ordered heading evidence before the general OCR text is truncated."""
    if not isinstance(ocr, str):
        return False
    lead = " ".join(ocr[:20000].upper().split())[:720]
    title = _START.search(lead)
    heading = _HEADER_HINT.search(lead, title.end(), min(len(lead), title.end() + 180)) if title else None
    if not heading:
        return False
    # TH x W x L only gives column order: a similarly headed metric or
    # unitless table must not be mistaken for an imperial-stock candidate.
    after = lead[heading.end():].translate(_PUNCT)
    return len(re.findall(r'\d *"', after)) >= 2


def unreadable_entry():
    """Keep a failed stock reading diagnostic; don't turn it into a model."""
    return dict(
        label="Lista raster para conferir",
        status="Lista localizada • linhas ilegíveis",
        note=("Identifiquei a lista de estoque, mas as duas leituras locais não confirmaram nenhuma linha. "
              "Use o PDF original ou uma imagem nítida da tabela inteira, incluindo os títulos das colunas. "
              "Nenhuma montagem ou exportação SKP liberada."),
        draft=None, focus=None, diagnostic=True, raster_stock_review=True,
        cut_list_unpositioned={"rows": [], "aprox_linhas_para_revisar": None, "technical_export_allowed": False},
    )


def original_single_image(page):
    """Keep native pixels only when the entire rendered page is one image."""
    try:
        if page.rotation or page.first_annot or page.first_widget:
            return None
        operations=page.get_bboxlog()
        if len(operations)!=1 or operations[0][0]!='fill-image':
            return None  # annotations and other marks must not disappear
        info=page.get_image_info(xrefs=True)
        if len(info)!=1:
            return None
        item=info[0]
        w,h=item["width"],item["height"]
        a,b,c,d,_,_=item["transform"]
        if (not item["xref"] or item.get("has-mask") or not 420<=min(w,h)<=max(w,h)<=2050
                or min(a,d)<=0 or abs(b)+abs(c)>.05
                or any(abs(u-v)>.7 for u,v in zip(item["bbox"],page.rect))):
            return None
        data=page.parent.extract_image(item["xref"])
        if not data or data.get("smask") or len(data["image"])>9_000_000:
            return None
        with Image.open(BytesIO(data["image"])) as raw:
            if raw.size!=(w,h) or raw.mode not in ("L","RGB"):
                return None
            return raw.convert("RGB")
    except (AttributeError,KeyError,TypeError,ValueError,OSError,RuntimeError):
        return None


def _inch(s):
    text=s.rstrip('" ').replace('-', ' ')
    parts=text.split()
    if len(parts)>2:
        raise ValueError("unexpected fraction format")
    if '/' in parts[-1]:
        numerator,denominator=map(int,parts[-1].split('/'))
        if denominator not in (2,4,8,16,32,64) or not 0<numerator<denominator:
            raise ValueError("ambiguous printed fraction")
    q=sum(map(Fraction,parts),start=Fraction(0))
    if q<=0:
        raise ValueError("no dimension")
    return float(q*Fraction(127,5))


def _rows(words):
    if not 8<=len(words)<=2500:
        return []
    size=median(y1-y0 for _, y0, _, y1, _ in words)
    tolerance=max(.002,min(.008,size*.42))
    out=[]
    for x0,y0,x1,y1,s in sorted(words,key=lambda w:((w[1]+w[3])/2,w[0])):
        cy=(y0+y1)/2
        if out and cy-out[-1][0]<=tolerance:
            out[-1][1].append((x0,x1,s))
        else:
            out.append((cy,[(x0,x1,s)]))
    return [(y,sorted(w)) for y,w in out]


def _parse(words):
    rows=_rows(words)
    names=("PART","NAME","QTY","MATERIAL")
    heading=None
    for idx,(y,row) in enumerate(rows[:15]):
        labels=[w[2].upper().rstrip('.') for w in row]
        if len(labels)<5 or tuple(labels[:4])!=names or not _AXIS.fullmatch(''.join(labels[4:])):
            continue
        if heading is not None:
            return None
        if not any(0<y-by<=.13 and _START.match(' '.join(w[2] for w in r)) for by,r in rows[:idx]):
            continue
        bounds=[row[n][0] for n in range(1,5)]
        if any(b-a<.044 for a,b in zip([row[0][0],*bounds],bounds)):
            continue
        heading=(idx,y,bounds)
    if heading is None:
        return None
    idx,head_y,bounds=heading
    for _, row in rows[idx+1:]:
        words=[w[2].upper().rstrip('.') for w in row]
        if tuple(words[:4])==names and _AXIS.fullmatch(''.join(words[4:])):
            return None  # A second table on the same image is not today's table.
    edges=[b-.012 for b in bounds]
    result=[]
    for y,words in rows[idx+1:]:
        columns=[[] for _ in range(5)]
        crossed=False
        for x0,x1,s in words:
            # A word crossing a column border makes this row ambiguous.
            area=sum(x0>=b for b in edges)
            crossed|=area<len(edges) and x1>edges[area]+.005
            columns[area].append(s)
        code,name,qty,material,dims=[' '.join(c) for c in columns]
        if not (len([c for c in columns if c])>=4 and code and qty and dims):
            continue  # group heading, footer or empty row
        code=code.upper()
        item=None
        match=_DIMS.fullmatch(dims.translate(_PUNCT))
        if not crossed and _ID.fullmatch(code) and _QTY.fullmatch(qty) and match and _NAME.fullmatch(name) and _NAME.fullmatch(material):
            try:
                sizes=[_inch(match[n]) for n in (1,2,3)]
                if sizes[0]<=250 and max(sizes)<=7000:
                    item=dict(code=code,name=name,quantity=int(qty),material=material,
                              twl_mm=sizes,footnote=match[4])
            except (ValueError,ZeroDivisionError):
                pass
        result.append((y,item))
    return head_y,bounds,result


def _same(a,b):
    return bool(a and b and a['name'].casefold()==b['name'].casefold()
                and a['material'].casefold()==b['material'].casefold()
                and all(a[k]==b[k] for k in ('code','quantity','twl_mm','footnote')))


def compare(first,second):
    """Keep only unique rows with matching data and position in both passes."""
    return _pair(_parse(first),_parse(second))


def _pair(left,right):
    if not (left and right) or any(abs(a-b)>.025 for a,b in zip([left[0],*left[1]],[right[0],*right[1]])):
        return None
    aa,bb=left[2],right[2]
    if max(len(aa),len(bb))>85:
        return None
    ids_a=Counter(a['code'] for _,a in aa if a)
    ids_b=Counter(b['code'] for _,b in bb if b)
    paired=[]
    for pos,a in aa:
        if not a or ids_a[a['code']]!=1 or ids_b[a['code']]!=1:
            continue
        nearby=[(y,b) for y,b in bb if abs(y-pos)<=.0085]
        if len(nearby)!=1 or not _same(a,nearby[0][1]):
            continue
        y,b=nearby[0]
        if sum(abs(x-y)<=.0085 for x,_ in aa)!=1:
            continue
        paired.append(a)
    return {"rows":paired,"aprox_linhas_para_revisar":max(len(aa),len(bb))-len(paired),
            "technical_export_allowed":False}


def _letter_heading(words, *, crop_hint=False):
    """Locate the printed stock headings without treating the drawing as columns."""
    rows=_rows(words)
    names=("NAME","QTY","MATERIAL") if crop_hint else ("PART","NAME","QTY","MATERIAL")
    found=[]
    for idx,(y,row) in enumerate(rows):
        labels=[w[2].upper().rstrip('.') for w in row]
        for j in range(len(row)-len(names)):
            if tuple(labels[j:j+len(names)])!=names:
                continue
            k=j+len(names)
            for n in range(1,min(5,len(row)-k)+1):
                if not _AXIS.fullmatch(''.join(labels[k:k+n])):
                    continue
                xs=[w[0] for w in row[j:k+1]]
                if len(xs)!=len(names)+1 or min(b-a for a,b in zip(xs,xs[1:]))<.037:
                    continue
                left=xs[0]-.022 if not crop_hint else xs[0]-.27*(xs[-1]-xs[0])
                title_rows=[(by,r) for by,r in rows[:idx] if .004<y-by<=.17
                            and _START.search(' '.join(w[2] for w in r if w[0]>=left-.015))]
                if len(title_rows)!=1:
                    continue
                found.append((idx,y,xs,title_rows[0][0],row[min(len(row)-1,k+n-1)][1],left))
    # Never choose between two competing captions on the same page.
    return (rows,found[0]) if len(found)==1 else None


# I and O are too easily confused with strokes or digits in compact tables.
_LETTER_ID = re.compile(r"[A-HJ-NP-Z]")
_GRID_INK = re.compile(r"[|_—=]{2,}")


def _letter_table(words):
    located=_letter_heading(words)
    if located is None:
        return None
    rows,(idx,y,xs,_,_,left)=located
    bounds=xs[1:]
    edges=[b-.012 for b in bounds]
    parsed=[]
    seen=[]
    for row_y,letters in rows[idx+1:]:
        visible=[w for w in letters if w[0]>=left and not _GRID_INK.fullmatch(w[2])]
        if not visible:
            continue
        text=' '.join(w[2] for w in visible)
        tokens=[k[2].upper().rstrip('.') for k in visible]
        if any(tuple(tokens[i:i+4])==("PART","NAME","QTY","MATERIAL") and
               any(_AXIS.fullmatch(''.join(tokens[i+4:i+4+n])) for n in range(1,6))
               for i in range(len(tokens)-4)):
            return None
        if re.match(r"^notes?\s*:",text,re.I):
            break
        columns=[[] for _ in range(5)]
        crossed=False
        for x0,x1,word in visible:
            area=sum(x0>=b for b in edges)
            crossed|=area<len(edges) and x1>edges[area]+.005
            columns[area].append((x0,x1,word))
        code,name,qty,mat,dim=[' '.join(x[2] for x in g) for g in columns]
        if not (_QTY.fullmatch(qty) and name and mat and dim.translate(_PUNCT).count('"')>=2):
            continue
        tag=code.upper()
        if _ID.fullmatch(tag):
            return None  # mixed schemes are a separate, unverified layout
        if not _LETTER_ID.fullmatch(tag) or len(columns[0])!=1:
            continue
        center=sum(columns[0][0][:2])/2
        seen.append((tag,center,row_y))
        item=None
        m=_DIMS.fullmatch(dim.translate(_PUNCT).upper())
        if not crossed and m and _NAME.fullmatch(name) and _NAME.fullmatch(mat):
            try:
                values=[_inch(m[n]) for n in (1,2,3)]
                if values[0]<=250 and max(values)<=7000:
                    item=dict(code=tag,name=name,quantity=int(qty),material=mat,twl_mm=values,footnote=m[4])
            except (ValueError,ZeroDivisionError,IndexError):
                pass
        parsed.append((row_y,item))
    ids=[ord(a) for a,_,_ in seen]
    if not 5<=len(ids)<=26 or ids!=sorted(set(ids)):
        return None
    if sum(b-a<=2 for a,b in zip(ids,ids[1:]))<.7*(len(ids)-1):
        return None
    xs_seen=[x for _,x,_ in seen]
    mid=median(xs_seen)
    if any(abs(x-mid)>.024 for x in xs_seen):
        return None
    return y,bounds,parsed


def compare_letters(first,second):
    """Require two matching alphabetic layouts as well as the exact row data."""
    report=_pair(_letter_table(first),_letter_table(second))
    if not report or len(report['rows'])<4:
        return None
    return {**report,"rotulos_por_letra":True}


def _table_crop_hint(words):
    located=_letter_heading(words,crop_hint=True)
    if located is None:
        return None
    rows,(idx,y,xs,title,right,left)=located
    span=xs[-1]-xs[0]
    # The final verifier still sees an exact five-column heading and title
    # in two new OCR reads. These coordinates just select a region to try.
    hits=[by for by,row in rows[idx+1:] if any(
        left<=a<xs[0]-.005 and _LETTER_ID.fullmatch(s.upper()) for a,_,s in row)]
    if len(hits)<6 or y-title>.145:
        return None
    rect=(max(0,left-.004),max(0,title-.019),min(1,max(right+.055,xs[-1]+.59*span)),min(1,max(hits)+.047))
    if (rect[2]-rect[0])*(rect[3]-rect[1])>.76 or rect[3]-y<.12:
        return None
    return rect


def tinted_table_hint(image):
    """Propose a region with long, consistently aligned pale colour bands.

    This is only a cheap routing/crop cue. A plain coloured diagram can
    enter the reader, but supplies no evidence of headings, units or rows.
    """
    if image is None or min(image.size)<600 or image.mode not in ("RGB","RGBA"):
        return None
    scale=360/max(image.size)
    thumb=image.resize(tuple(round(v*scale) for v in image.size),Image.Resampling.BILINEAR).convert('HSV')
    w,h=thumb.size
    if min(w,h)<130:
        return None
    points=thumb.load()
    q=max(5,round(w*.025))
    gap=max(4,round(w*.021))
    minimum=round(w*.22)
    groups={}
    for y in range(0,h,2):
        start,last,count=None,None,0
        def save():
            if start is None or not minimum<=last-start<=w*.79 or count<.61*(last-start+1):
                return
            key=((start+q//2)//q,(last+q//2)//q)
            groups.setdefault(key,[]).append((y,start,last))
        for x in range(w):
            _,sat,value=points[x,y]
            if not (26<=sat<=160 and 156<=value<=253):
                continue
            if last is None or x-last>gap:
                save()
                start,count=x,0
            last=x
            count+=1
        save()
    found=[]
    for values in groups.values():
        run=[]
        for item in [*values,None]:
            if item is None or (run and item[0]-run[-1][0]>h*.048):
                if len(run)>=12:
                    top,bottom=run[0][0],run[-1][0]
                    if .145*h<=bottom-top<=.78*h and len(run)*2>=.44*(bottom-top+1):
                        found.append((median(a for _,a,_ in run)/w,top/h,median(b for _,_,b in run)/w,bottom/h))
                run=[]
            if item is not None:
                run.append(item)
    if not found:
        return None
    first=max(found,key=lambda r:(r[2]-r[0])*(r[3]-r[1]))
    a,b,c,d=first
    if any(abs(x-a)>.048 or abs(y-c)>.048 or min(v,d)-max(u,b)<.55*min(d-b,v-u)
           for x,u,y,v in found):
        return None
    return max(0,a-.016),max(0,b-.069),min(1,c+.021),min(1,d+.019)

def _read_pair(source,tessdata):
    second=ImageOps.autocontrast(source)
    scale=min(2,2650/max(source.size))
    if scale>1.08:
        second=second.resize(tuple(round(x*scale) for x in second.size),Image.Resampling.BICUBIC)
    return _words(source,tessdata),_words(second,tessdata)

def _words(image,tessdata):
    f=BytesIO()
    image.convert('RGB').save(f,format='PNG')
    p=fitz.Pixmap(f.getvalue())
    with fitz.open('pdf',p.pdfocr_tobytes(language='eng',tessdata=str(tessdata))) as d:
        page=d[0]
        w,h=page.rect.width,page.rect.height
        return [(a/w,b/h,c/w,e/h,s) for a,b,c,e,s,*_ in page.get_text('words')]


def entries(image,tessdata, *, report_unreadable=False, panel=None, panel_only=False):
    if image is None or not (tessdata/'eng.traineddata').is_file():
        return []
    if min(image.size)<420:
        return [unreadable_entry()] if report_unreadable else []
    def read_panel(rect):
        l,t,r,bottom=rect
        w,h=image.size
        crop=image.crop((round(l*w),round(t*h),round(r*w),round(bottom*h))).convert('L')
        if min(crop.size)<420:
            return None
        crop.thumbnail((2050,2050),Image.Resampling.LANCZOS)
        return compare_letters(*_read_pair(crop,tessdata))
    try:
        if panel_only:
            report=read_panel(panel) if panel else None
        else:
            source=image.convert('L')
            # Keep both OCR operations bounded in pixel count.
            source.thumbnail((2050,2050),Image.Resampling.LANCZOS)
            a,b=_read_pair(source,tessdata)
            report=compare(a,b)
            if not report or not report['rows']:
                report=compare_letters(a,b)
            if not report and (report_unreadable or panel):
                r1,r2=_table_crop_hint(a),_table_crop_hint(b)
                rect=None
                if r1 and r2 and all(abs(x-y)<=.036 for x,y in zip(r1,r2)):
                    rect=(min(r1[0],r2[0]),min(r1[1],r2[1]),max(r1[2],r2[2]),max(r1[3],r2[3]))
                if panel and (rect is None or max(abs(x-y) for x,y in zip(panel,rect))<.075):
                    rect=panel
                if rect:
                    report=read_panel(rect)
    except (ValueError,TypeError,RuntimeError,OSError,OverflowError):
        report=None
    if not report or not report['rows']:
        return [unreadable_entry()] if report_unreadable else []
    note=["Lista de estoque da imagem, em espessura × largura × comprimento. Apenas linhas que coincidiram nas duas leituras.",
          "A lista não define posições, desníveis das frentes, encaixes ou folgas. Para isso, confira as cotas nos detalhes do móvel."]
    def fmt(mm):
        return f'{mm:.6f}'.rstrip('0').rstrip('.').replace('.',',')
    for row in report['rows']:
        dims=' × '.join(map(fmt,row['twl_mm']))
        mark=f" (nota {row['footnote']} no desenho)" if row['footnote'] else ""
        note.append(f"{row['code']} · {row['name']}: {row['quantity']} un. de {dims} mm{mark}")
    if report.get('rotulos_por_letra'):
        note.append('Códigos de uma letra: I e O ficam para conferência manual; nenhuma letra foi completada pela sequência.')
    if report['aprox_linhas_para_revisar']:
        note.append("Outras linhas da imagem ficaram para revisão: as leituras não coincidiram.")
    note.append("Nenhuma montagem ou exportação SKP liberada.")
    n=len(report['rows'])
    return [dict(label="Lista raster em polegadas", status=f"{n} linhas coincidentes • só estoque",
                 note="\n".join(note), draft=None,focus=None,diagnostic=True,
                 raster_stock_review=True,cut_list_unpositioned=report)]
