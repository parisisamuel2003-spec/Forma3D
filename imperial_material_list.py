"""Read explicitly dimensioned native PDF cut lists without placing the parts.

A row only establishes stock dimensions in thickness × width × length order.
It does not establish a cabinet's geometry, alignments or cut instructions.
"""
from dataclasses import dataclass
import re

import fitz

from shelf_chain_assembly_review import inches

_TITLES = {"material list", "materials list", "cut list"}
_HEADER = re.compile(r"t\s*[x×]\s*w\s*[x×]\s*l(?:\s*\((?:in\.?|inches)\))?", re.I)
_HARDWARE = re.compile(
    r"(?:(?:piano|euro[- ]style|concealed|overlay|butt|cup) )?(?:hinges?|handles?|pulls?|screws?|bolts?|washers?|casters?)"
    r"|adjustable cabinet legs?|drawer slides?", re.I)
_DRAWER_ROLES = {key:re.compile(pattern) for key,pattern in (
    ("face",r"drawer faces?"),("ends",r"drawer fronts? and backs?"),
    ("side",r"drawer sides?"),("floor",r"drawer bottoms?"),
)}
_SCOPE = re.compile(r"(?:cabinet|carcass|case|door|doors|drawer|drawers|frame|shelf|shelves)", re.I)
_DESC = re.compile(r"([1-9][0-9]?)\s+([A-Za-z][^()\r\n]{0,89}?)\s*\(([1-9][0-9]?)\)\s*(.*)")
_LIKE_ROW = re.compile(r"^[1-9][0-9]?\s+[A-Za-z].*")
_DIM = r'(?:\d{1,3}(?:[ -]\d{1,2}/\d{1,2})?|\d{1,2}/\d{1,2})\s*"'
_TRIPLE = re.compile(rf'({_DIM})\s*[x×]\s*({_DIM})\s*[x×]\s*({_DIM})', re.I)
_UNICODE = str.maketrans({'⁄':'/','∕':'/','″':'"','”':'"','“':'"'})
_ADJUSTABLE = re.compile(r"\badjustable shel(?:f|ves)\b|\bshel(?:f|ves) (?:is|are|to be) adjustable\b")
_IGNORABLE = re.compile(r"^[ \t\u2007\u202f]*$")


@dataclass(frozen=True)
class _Line:
    left: float
    right: float
    baseline: float
    font: float
    text: str


def _text(spans, font, y):
    result = []
    for i, span in enumerate(spans):
        s = span["text"]
        # The source can emit "233⁄4"; only an actual raised numerator
        # supplies the missing boundary between the whole value and fraction.
        if (i and i+2<len(spans) and spans[i-1]["text"].rstrip()[-1:].isdigit()
                and re.fullmatch(r"\d{1,2}",s)
                and .35*font<=span["size"]<=.80*font
                and .12*font<=y-span["origin"][1]<=.8*font
                and spans[i+1]["text"] in ("⁄","∕","/")
                and re.fullmatch(r"\d{1,2}",spans[i+2]["text"])
                and spans[i+2]["size"]<=.8*font):
            result.append(" ")
        result.append(s)
    return " ".join("".join(result).translate(_UNICODE).split())


def _lines(page):
    data=page.get_text("dict",flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)
    for block in data["blocks"]:
        if block["type"]!=0:
            continue
        for line in block["lines"]:
            if line["dir"] != (1.,0.):
                continue
            spans=[s for s in line["spans"] if not _IGNORABLE.fullmatch(s["text"])]
            if not spans:
                continue
            main=max(spans,key=lambda s:s["size"])
            base,fs=main["origin"][1],main["size"]
            x0,_,x1,_=line["bbox"]
            yield _Line(x0,x1,base,fs,_text(spans,fs,base))


def _dimensions(text):
    found=_TRIPLE.fullmatch(text)
    if not found:
        return None
    try:
        return [float(inches(re.sub(r'\s+"','"',s.replace('-',' ')))*127/5)
                for s in found.groups()]
    except ValueError:
        return None


def _table(lines, axis, title, next_axis, page, previous=None):
    fs=axis.font
    tol=.22*fs
    left=title.left-fs
    # Use the title/axis location, not fixed page coordinates. The columns
    # must stand apart and share a typographic row baseline.
    scope=[l.text for l in lines if left<=l.left<axis.left-fs and l.right<axis.left
           and abs(l.baseline-axis.baseline)<=tol and _SCOPE.fullmatch(l.text)]
    group=scope[0] if len(scope)==1 else ""
    candidates=[]
    for l in lines:
        if not (axis.baseline+tol<l.baseline<next_axis and left<=l.left<axis.left-fs
                and .65*fs<=l.font<=1.4*fs):
            continue
        if _LIKE_ROW.fullmatch(l.text):
            candidates.append(l)
    candidates.sort(key=lambda l:l.baseline)
    last=axis.baseline
    rows=[]
    hardware=[]
    nums=[]
    names=set()
    used_dimensions=set()
    for l in candidates:
        if l.baseline-last>3.2*fs:
            break
        m=_DESC.fullmatch(l.text)
        if m is None or len(nums)>=60:
            return None
        code,name,count,tail=m.groups()
        name=name.strip()
        n=int(code)
        if nums:
            expected=nums[-1]+1
        elif n!=1 and previous and previous["page"]==page-1 and previous["group"]==group:
            expected=previous["last_number"]+1
        else:
            expected=1
        if not name or name.casefold() in names or n!=expected:
            return None
        right=[r for r in lines if (r is not l and abs(r.baseline-l.baseline)<=tol
                 and axis.left-2.6*fs<=r.left<=axis.left+3.5*fs and r.left>l.right
                 and re.match(r"^[0-9]",r.text))]
        if len(right)>1 or (tail and right):
            return None
        if _HARDWARE.fullmatch(name):
            # Hardware is counted separately, never inferred as a board
            # from its row, even if it happens to have three measurements.
            hardware.append(dict(number=n,name=name,quantity=int(count)))
        else:
            dims=_dimensions(tail or (right[0].text if right else ""))
            if dims is None:
                return None
            rows.append(dict(number=n,name=name,quantity=int(count),twl_mm=dims))
        used_dimensions.update(right)
        names.add(name.casefold())
        nums.append(n)
        last=l.baseline
    if len(rows)<2:
        return None
    # Do not silently drop an adjacent dimensions row with a missing label.
    if any(r not in used_dimensions and axis.baseline+tol<r.baseline<min(next_axis,last+3.2*fs)
           and axis.left-2.6*fs<=r.left<=axis.left+3.5*fs
           and _TRIPLE.fullmatch(r.text) for r in lines):
        return None
    return dict(page=page,group=group,rows=rows,hardware=hardware,last_number=nums[-1],
                continued=nums[0]!=1)


def inspect(doc):
    """Return dimensioned rows with source pages, or an invalid-table diagnostic."""
    if doc.needs_pass or not 1<=len(doc)<=22:
        return None
    tables=[]
    invalid=[]
    adjustable=False
    for page in doc:
        native=page.get_text()
        adjustable |= bool(_ADJUSTABLE.search(" ".join(native.casefold().split())))
        if not any(w in native.casefold() for w in _TITLES):
            continue
        if page.rotation:
            continue
        lines=list(_lines(page))
        axes=[l for l in lines if _HEADER.fullmatch(l.text) and l.font>=5]
        titles=[l for l in lines if l.text.casefold() in _TITLES]
        for axis in axes:
            candidates=[t for t in titles if 0<axis.baseline-t.baseline<=5*axis.font
                        and axis.font<axis.left-t.left<=23*axis.font]
            if not candidates:
                continue
            title=max(candidates,key=lambda t:(t.baseline,t.left))
            bottom=min((h.baseline for h in axes if h.baseline>axis.baseline
                        and abs(h.left-axis.left)<8*axis.font),default=page.rect.height)
            previous=tables[-1] if tables and (not invalid or invalid[-1]<tables[-1]["page"]) else None
            if table:=_table(lines,axis,title,bottom,page.number+1,previous):
                tables.append(table)
            else:
                invalid.append(page.number+1)
            if len(tables)+len(invalid)>8:
                return None
    if not (tables or invalid):
        return None
    return dict(tables=tables,unread_pages=sorted(set(invalid)),adjustable_shelf=adjustable,
                technical_export_allowed=False)


def entries(doc):
    try:
        report=inspect(doc)
    except (ValueError,RuntimeError):
        return []
    if not report:
        return []
    phases=["A lista informa o tamanho de cada peça, não a posição da montagem."]
    if report["adjustable_shelf"]:
        phases.append("Prateleira ajustável: informe a altura escolhida da face inferior "
                      "da prateleira, medida a partir da base externa.")
    drawer=[]
    for table in report["tables"]:
        matches={key:[r for r in table["rows"] if pattern.fullmatch(r["name"].casefold())]
                 for key,pattern in _DRAWER_ROLES.items()}
        if all(len(rows)==1 for rows in matches.values()):
            rows={k:v[0] for k,v in matches.items()}
            if rows["face"]["quantity"]==rows["floor"]["quantity"] and all(
                    rows[k]["quantity"]==2*rows["floor"]["quantity"] for k in ("ends","side")):
                drawer.append((table["page"],rows))
    if drawer:
        phases.append("Gaveta: a lista separa a frente decorativa da caixa. Para posicionar as peças, "
                      "confirme os encaixes e os recuos da frente em uma vista cotada, "
                      "e a posição do fundo em um corte.")
    phases.append("Inclua um corte cotado para os recuos e as posições ainda não informados. Nenhum SKP será gerado só pela lista.")
    if report["unread_pages"]:
        n=", ".join(map(str,report["unread_pages"]))
        phases.append(f"Lista sem conferência completa nas páginas {n} do PDF; confira as linhas e as unidades no original.")
    sections=[]
    count=0
    def mm(n):
        return f"{n:.6f}".rstrip('0').rstrip('.').replace('.',',')
    for table in report["tables"]:
        formatted=[]
        for row in table["rows"]:
            dims=" × ".join(map(mm,row["twl_mm"]))
            count+=row["quantity"]
            formatted.append(f"{row['number']}. {row['name']}: {row['quantity']} × ({dims}) mm")
        for item in table['hardware']:
            formatted.append(f"{item['number']}. {item['name']}: {item['quantity']} "
                             "(ferragem, sem geometria a partir da lista)")
        section=f"Pág. {table['page']} do PDF"
        if table['group']:
            section+=f" · {table['group']}"
        if table['continued']:
            section+=" · numeração em continuação"
        sections.append(section+" — espessura × largura × comprimento\n"+"\n".join(formatted))
    status=(f"{count} peças listadas • posições pendentes" if count else
            "Lista identificada • cotas ainda não conferidas")
    note="\n".join(phases)+("\n\n"+"\n\n".join(sections) if sections else "")
    options={}
    if len(drawer)==1 and not report["unread_pages"]:
        page_number,rows=drawer[0]
        options["rabbet_drawer_stock"]={k:r["twl_mm"] for k,r in rows.items()}
        from native_rabbet_detail import extract
        page=doc[page_number-1]  # don't borrow a callout from another drawing
        try:
            detail=extract(page,list(_lines(page)),side_number=rows["side"]["number"],
                           side_thickness_mm=rows["side"]["twl_mm"][0],
                           end_thickness_mm=rows["ends"]["twl_mm"][0])
        except (ValueError,RuntimeError,OverflowError):
            detail=None
        if detail:
            t,h,d=rows["side"]["twl_mm"]
            _,end_h,end_width=rows["ends"]["twl_mm"]
            _,floor_depth,floor_width=rows["floor"]["twl_mm"]
            if (abs(h-end_h)>.005 or abs(d-floor_depth)>.005
                    or abs(end_width+2*(t-detail["depth_mm"])-floor_width)>.005):
                detail=None
        if detail:
            options["rabbet_drawer_detail"]=detail
            note+=f"\n\nDetalhe vetorial da lateral, pág. {page_number}: profundidade do rebaixo {mm(detail['depth_mm'])} mm. Confira o detalhe antes de confirmar o encaixe."
    return [dict(label="Listas de corte em polegadas",status=status,note=note,draft=None,focus=None,
                 diagnostic=True,cut_list_unpositioned=report,**options)]
