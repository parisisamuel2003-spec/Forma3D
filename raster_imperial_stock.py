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
    left,right=_parse(first),_parse(second)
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


def _words(image,tessdata):
    f=BytesIO()
    image.convert('RGB').save(f,format='PNG')
    p=fitz.Pixmap(f.getvalue())
    with fitz.open('pdf',p.pdfocr_tobytes(language='eng',tessdata=str(tessdata))) as d:
        page=d[0]
        w,h=page.rect.width,page.rect.height
        return [(a/w,b/h,c/w,e/h,s) for a,b,c,e,s,*_ in page.get_text('words')]


def entries(image,tessdata, *, report_unreadable=False):
    if image is None or not (tessdata/'eng.traineddata').is_file():
        return []
    if min(image.size)<420:
        return [unreadable_entry()] if report_unreadable else []
    try:
        source=image.convert('L')
        # Bounded memory. Use the original/size-limited gray and another
        # rendering with contrast adjustment and a different pixel density.
        source.thumbnail((2050,2050),Image.Resampling.LANCZOS)
        second=ImageOps.autocontrast(source)
        scale=min(2,2650/max(source.size))
        if scale>1.08:
            second=second.resize(tuple(round(x*scale) for x in second.size),Image.Resampling.BICUBIC)
        report=compare(_words(source,tessdata),_words(second,tessdata))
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
    if report['aprox_linhas_para_revisar']:
        note.append("Outras linhas da imagem ficaram para revisão: as leituras não coincidiram.")
    note.append("Nenhuma montagem ou exportação SKP liberada.")
    n=len(report['rows'])
    return [dict(label="Lista raster em polegadas", status=f"{n} linhas coincidentes • só estoque",
                 note="\n".join(note), draft=None,focus=None,diagnostic=True,
                 raster_stock_review=True,cut_list_unpositioned=report)]
