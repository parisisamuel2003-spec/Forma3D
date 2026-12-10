"""Review a dual-unit cut list without converting a drawing's scale to positions."""
import re
from fractions import Fraction

from pine_bookcase_review import _inch, _LABEL

_TRIAD = rf"({_LABEL})\s*x\s*({_LABEL})\s*x\s*({_LABEL})"
_METRIC = r"(\d+)\s*x\s*(\d+)\s*x\s*(\d+)"
_ROLES = {"A": ("side", 2), "B": ("shelf and top", 4),
          "C": ("kick board", 1), "D": ("back", 1)}
_ROW = re.compile(rf"([A-D])\s*\n([^\n]+)\n(\d+)\n([^\n]+)\n{_TRIAD}\n{_METRIC}\n(?:[\d.]+|sheet)", re.I)

def _mm(xs):
    return tuple(float(x*127/5) for x in xs)

def _agree(imperial, metric):
    return all(abs(i*127/5-int(m))<=Fraction(1,2) for i,m in zip(imperial,metric))

def inspect(doc):
    """Validate four labeled rows plus corroborating exterior evidence; no CAD."""
    try:
        return _inspect(doc)
    except (ValueError, RuntimeError):
        return None

def _inspect(doc):
    if doc.needs_pass or not 3<=len(doc)<=18 or any(p.rotation for p in doc):
        return None
    # Split responsibilities: a visible general dimension never becomes a
    # positioning measurement just because the illustration is to scale.
    general, views, tables = [], [], []
    for p in doc:
        blocks = [b[4].strip() for b in p.get_text("blocks") if b[6]==0]
        text = " ".join(" ".join(b.lower().split()) for b in blocks)
        if "bookshelf build plan" not in text or "toolsandshop.com" not in text:
            continue
        for label,out in (("overall size",general),("overall",views)):
            for m in re.finditer(rf"\b{label} {_TRIAD} in \(w x d x h\), {_METRIC} mm", text):
                vals=tuple(map(_inch,m.groups()[:3]))
                if not _agree(vals,m.groups()[3:]):
                    return None
                out.append((p.number+1,vals))
        if not ("cut list and materials" in text and "t x w x l (in) mm" in text):
            continue
        rows = {}
        for b in blocks:
            m = _ROW.fullmatch(b)
            if not m:
                continue
            code,label,qty,_stock,*sizes=m.groups()
            if code in rows or _ROLES.get(code)!=(label.lower().strip(),int(qty)):
                return None
            dims=tuple(map(_inch,sizes[:3]))
            if not _agree(dims,sizes[3:]):
                return None
            rows[code]=(int(qty),dims)
        if tuple(rows)!=tuple(_ROLES):
            return None
        tables.append((p.number+1,rows))
    if len(general)!=1 or len(views)!=1 or len(tables)!=1:
        return None
    cover,w_d_h=general[0]
    view,view_dims=views[0]
    cut,rows=tables[0]
    if w_d_h!=view_dims or len({cover,view,cut})!=3:
        return None
    w,d,h=w_d_h
    _,(st,sd,sh)=rows["A"]
    _,(bt,bd,bw)=rows["B"]
    _,(kt,kh,kw)=rows["C"]
    _,(ft,fw,fh)=rows["D"]
    if not (w==2*st+bw==fw and d==sd+ft and sd==bd and h==sh==fh
            and kw==bw and 0<kt<sd and kh+4*bt<h):
        return None
    return {"outer_mm":_mm(w_d_h),"cut_page":cut,"view_page":view,
            "cut_rows":{code:{"quantity":q,"thickness_width_length_mm":_mm(dims)}
                        for code,(q,dims) in rows.items()},
            "position_requirements":["alturas das prateleiras medidas a partir da base",
                                     "posição frente-trás do rodapé"],
            "pieces":[],"technical_export_allowed":False}


_NAMES = {"A": "Laterais", "B": "Tampo e prateleiras",
          "C": "Rodapé", "D": "Fundo"}


def entries(doc):
    """Surface cut evidence from this layout without implying a 3D model."""
    if doc.needs_pass or not len(doc):
        return []
    cover = " ".join(doc[0].get_text().casefold().split())
    if "bookshelf build plan" not in cover or "toolsandshop.com" not in cover:
        return []
    entry = {"label": "Estante reta — lista de corte",
             "diagnostic": True, "bookcase_unverified": True,
             "draft": None, "focus": None}
    report = inspect(doc)
    if not report:
        return [{**entry, "status": "Estante reconhecida • sem modelo 3D",
                 "note": "A lista de corte ou as medidas gerais não puderam ser conferidas. "
                         "Confira se a lista e a vista originais estão no PDF."}]
    count = sum(row["quantity"] for row in report["cut_rows"].values())
    w, d, h = report["outer_mm"]
    def metric(n):
        return f"{n:g}".replace(".", ",")
    lines = []
    for code, row in report["cut_rows"].items():
        sizes = " × ".join(map(metric, row["thickness_width_length_mm"]))
        lines.append(f"{_NAMES[code]}: {row['quantity']} × ({sizes}) mm")
    note = ("Para montar, falta um corte cotado com as alturas da base e das prateleiras "
            "e a distância da frente das laterais até a frente do rodapé. "
            "Sem essas posições, nenhum SKP é gerado.\n\n"
            f"Lista da pág. {report['cut_page']} (espessura × largura × comprimento):\n"
            + "\n".join(lines)
            + f"\n\nMedidas gerais na pág. {report['view_page']}: "
              f"L {metric(w)} × P {metric(d)} × A {metric(h)} mm.")
    return [{**entry, "status": f"{count} chapas lidas • faltam posições de montagem",
             "note": note}]
