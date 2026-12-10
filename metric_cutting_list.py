"""Read rectangular blank sizes and counts from a ruled metric cutting list."""
from collections import Counter
import re

import fitz

_HEADING = re.compile(r"(?:CUT(?:TING)? LIST(?: & PARTS)?)", re.I)
_SIZE = re.compile(r"size (?:h x w|l x w|length x width)\s*\(mm\)")
_DIM = re.compile(r"(\d{2,4})\s*[x×]\s*(\d{2,4})", re.I)
_BOARD = re.compile(r"(\d{1,2})\s*mm\s+(?:MDF|MDP|plywood|melamine|particleboard)", re.I)
_NAME = re.compile(r"(?:left |right |fixed |adjustable |upper |lower )?"
                   r"(?:sides?|top|bottom|base|back|shel(?:f|ves)|panels?|dividers?|doors?)"
                   r"(?: & (?:fixed shelf|bottom))?", re.I)


def _normalized(txt):
    return " ".join((txt or "").split()).casefold()


def extract(page, text):
    if page.rotation or not re.search(r"\bcut(?:ting)? list\b",text,re.I) or len(text)>12000:
        return []
    detect = getattr(page,"find_tables",None)
    if detect is None:
        return []
    headings = [fitz.Rect(line["bbox"]) for b in page.get_text("dict",
        flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]
        for line in b.get("lines",())
        if _HEADING.fullmatch("".join(s["text"] for s in line["spans"]).strip())]
    if not headings:
        return []
    try:
        tables = detect(strategy="lines").tables
    except (OSError,RuntimeError,ValueError):
        return []
    result = []
    for table in tables:
        r = fitz.Rect(table.bbox)
        if not any(0 <= r.y0-h.y1 <= 32 and abs(r.x0-h.x0) <= 12 for h in headings):
            continue
        raw = table.extract()
        if not 3 <= len(raw) <= 60 or any(len(row)!=4 for row in raw):
            continue
        name, mat, unit, count = map(_normalized,raw[0])
        if (name not in ("item","part","description") or mat != "material"
                or not _SIZE.fullmatch(unit) or count not in ("no.","qty","quantity")):
            continue
        parsed = []
        for row,cells in zip(raw[1:],table.rows[1:]):
            name, mat, size, qty = (" ".join((c or "").split()) for c in row)
            extent = _DIM.fullmatch(size)
            if not extent or not re.fullmatch(r"\d{1,2}",qty) or not 1<=int(qty)<=50:
                return []
            if any(c is None for c in cells.cells) or len(cells.cells)!=4:
                return []
            rc = fitz.Rect(cells.cells[0]) | fitz.Rect(cells.cells[-1])
            focus = [v/axis for v,axis in zip(rc,(page.rect.width,page.rect.height)*2)]
            length,width = map(int,extent.groups())
            if not 25<=min(length,width)<=max(length,width)<=6000:
                return []
            board = _BOARD.fullmatch(mat)
            thickness = int(board[1]) if board else None
            if not _NAME.fullmatch(name) or thickness is None or not 2<=thickness<=60 or min(length,width)<2*thickness:
                thickness = None
            parsed.append({"name":name,"quantity":int(qty),"flat_mm":(length,width),
                           "thickness_mm":thickness,"focus":focus})
        counts = Counter(row["name"].casefold() for row in parsed if row["name"])
        if any(n>1 for n in counts.values()) or sum(row["thickness_mm"] is not None for row in parsed)<2:
            return []
        result.append(parsed)
    return result[0] if len(result)==1 else []


def entries(page,text):
    out = []
    for index,row in enumerate(extract(page,text),1):
        label = row["name"] or f"Linha {index} sem identificação"
        qty,thick = row["quantity"],row["thickness_mm"]
        dims = [*row["flat_mm"],thick]
        item = {"label":label,"focus":row["focus"],"draft":None}
        if thick is None:
            a,b = row["flat_mm"]
            item["status"] = "Chapa sem identificação ou espessura comprovada"
            item["note"] = f"A linha indica {qty} un. de {a} × {b} mm. Não herdei nome ou espessura da linha acima."
        else:
            a,b,c = dims
            item["status"] = "Quantidade e dimensões lidas na lista de corte"
            item["note"] = (f"Lista: {qty} un. de {a} × {b} × {c} mm. "
                            "O SKP inclui uma chapa bruta avulsa para revisão, sem usinagem ou montagem.")
            item["draft"] = {"kind":"partial","native_reference_volume":"chapa","reference_section":index,
                             "model":{"unit":"mm","overall_mm":dims,"questions":[],"warnings":[],
                                      "pieces":[{"name":label,"shape":"box","origin_mm":[0,0,0],"size_mm":dims}]}}
        out.append(item)
    return out
