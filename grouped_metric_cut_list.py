"""Read native, explicitly grouped metric cut lists; never assign assembly positions."""
from collections import defaultdict
from decimal import Decimal
import re
import unicodedata

import fitz

_TITLE = re.compile(r"lista de (?:materiais|corte|pecas)\.?")
_STOP = re.compile(r"(?:materiais (?:extras|complementares)|ferragens|acessorios)\.?")
_GROUP = re.compile(r"(corpo do (?:gaveteiro|armario|movel)|gaveta(?: \d{1,2})?)\s*"
                    r"\(\s*(compensado|mdf|mdp)\s+(?:de\s+)?(\d{1,2})\s*mm\s*\)\.?")
_NUMBER = r"(\d{1,4}(?:[.,]\d{1,2})?)"
_ITEM = re.compile(rf"(\d{{1,2}})\s+pecas?\s+de\s+{_NUMBER}\s*mm\s*[x×]\s*{_NUMBER}\s*mm\s*"
                   r"\(\s*(laterais?|base\s*/\s*topo|base|topo|tampo|fundo|porta|traseira|frente)\s*\)\.?")
_BULLETS = {"•","▪","◦","●","–","-"}
_ROLES = {
    "body": {"laterais","lateral","base/topo","base","topo","tampo","fundo","porta"},
    "drawer": {"laterais","lateral","fundo","traseira","frente"},
}


def _clean(label):
    s = unicodedata.normalize("NFKD",label.casefold())
    return " ".join("".join(c for c in s if not unicodedata.combining(c)).split())


def _lines(page):
    for block in page.get_text("dict",flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in block.get("lines",()):
            x,y = line["dir"]
            if x > .99 and abs(y)<.03:
                s = "".join(t["text"] for t in line["spans"]).strip()
                if s:
                    yield s,fitz.Rect(line["bbox"])


def _focus(page,box):
    return [v/a for v,a in zip(box,(page.rect.width,page.rect.height)*2)]


def read(page):
    if page.rotation:
        return []
    rows = sorted(_lines(page),key=lambda v:(v[1].y0,v[1].x0))
    if not 8 <= len(rows) <= 180:
        return []
    title = [r for s,r in rows if _TITLE.fullmatch(_clean(s))]
    stop = [r for s,r in rows if _STOP.fullmatch(_clean(s))]
    if len(title)!=1 or len(stop)!=1 or title[0].y1>=stop[0].y0:
        return []
    x = title[0].x0
    if abs(stop[0].x0-x)>12:
        return []
    source = [(s,r) for s,r in rows if title[0].y1<=r.y0 and r.y1<=stop[0].y0]
    bullets = [r for s,r in source if s in _BULLETS]
    groups = defaultdict(list)
    headers = {}
    group = None
    used_bullets = set()
    for label,box in source:
        if label in _BULLETS:
            continue
        text = _clean(label)
        if m := _GROUP.fullmatch(text):
            group = m[1]
            thickness = int(m[3])
            if group in headers or abs(box.x0-x)>12 or not 3<=thickness<=60:
                return []
            headers[group] = (m[2],thickness,box)
            continue
        if not group or len(headers)>6:
            return []
        inline = text[0] in _BULLETS
        if inline:
            text = text[1:].strip()
        marker = [i for i,r in enumerate(bullets) if 0<=r.x0-x+12<=24
                  and 4<=box.x0-r.x1<=55 and abs(r.y0-box.y0)<=2]
        if (inline and abs(box.x0-x)>12) or (not inline and (len(marker)!=1 or marker[0] in used_bullets)):
            return []
        if not inline:
            used_bullets.add(marker[0])
        m = _ITEM.fullmatch(text)
        if not m:
            return []
        role = re.sub(r"\s*/\s*","/",m[4])
        role = {"lateral":"laterais","tampo":"topo"}.get(role,role)
        typ = "body" if group.startswith("corpo ") else "drawer"
        roles = groups[group]
        if (role not in _ROLES[typ] or role in {r["role"] for r in roles}
                or (role == "base/topo" and any(r["role"] in {"base","topo","tampo"} for r in roles))
                or (role in {"base","topo","tampo"} and any(r["role"] == "base/topo" for r in roles))):
            return []
        material,thickness,header = headers[group]
        a,b = (Decimal(v.replace(",",".")) for v in m.groups()[1:3])
        count = int(m[1])
        if not (1<=count<=20 and 2*thickness<=min(a,b)<=max(a,b)<=6000):
            return []
        if (role == "base/topo" and count!=2) or box.y0<header.y1:
            return []
        roles.append({"group":group,"role":role,"quantity":count,
                      "size_mm":[float(a),float(b),thickness],"material":material,
                      "page":page.number+1,"focus":_focus(page,box),
                      "thickness_focus":_focus(page,header)})
    if (len(used_bullets) != len(bullets)
            or sum(g.startswith("corpo ") for g in headers)!=1
            or not any(g.startswith("gaveta") for g in headers)
            or any(len(groups[g])<2 for g in headers)):
        return []
    return [r for items in groups.values() for r in items]


def entries(page):
    out = []
    for i,r in enumerate(read(page),1):
        name = f"{r['group'].capitalize()} - {r['role'].replace('/',' / ')}"
        size = r["size_mm"]
        a,b,c = size
        out.append({"label":name,"focus":r["focus"],"cut_list":r,
                    "status":"Cotas e quantidade encontradas na lista",
                    "note":f"Pág. {r['page']}: {r['quantity']} un. de {a:g} × {b:g} × {c:g} mm. "
                           "Espessura herdada só do título deste grupo. "
                           "SKP de uma chapa bruta avulsa; sem posição ou usinagem.",
                    "draft":{"kind":"partial","native_reference_volume":"chapa","reference_section":i,
                             "model":{"unit":"mm","overall_mm":size,"questions":[],"warnings":[],
                                      "pieces":[{"name":name,"shape":"box","origin_mm":[0,0,0],"size_mm":size}]}}})
    return out
