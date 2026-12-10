"""Use metric dimensions from the public uCAD cut sheet; distinguish cut and placement."""
import re
from fractions import Fraction

from pine_bookcase_review import _inch

_SOURCE="ucad.app/plans/bookshelf/"
_ROLES={"A":("back",1),"B":("side",2),"C":("top / bottom / shelf",6),"D":("kick",1)}
_DIM=re.compile(r'(\d+) mm (\d+(?: \d+/\d+)?|\d+/\d+)"')


def _text(page):
    return " ".join(page.get_text().casefold().split())


def _rows(page):
    result={}
    for block in page.get_text("blocks"):
        fields=block[4].strip().splitlines()
        if not fields or fields[0] not in _ROLES:
            continue
        code=fields[0]
        if len(fields)!=6 or code in result or not fields[2].isdecimal():
            return None
        label,qty=fields[1],int(fields[2])
        if (label,qty)!=_ROLES[code]:
            return None
        dims=[]
        for f in fields[3:]:
            m=_DIM.fullmatch(f)
            if not m:
                return None
            mm=int(m[1])
            inch=_inch(m[2].replace(" ","-"))
            # Inch labels in this source are rounded to 1/16 in.
            if mm<=0 or abs(Fraction(mm)-inch*Fraction(127,5))>Fraction(127,160):
                return None
            dims.append(mm)
        result[code]={"quantity":qty,"size_mm":tuple(dims)}
    return result if set(result)==set(_ROLES) else None


def inspect(doc):
    if doc.needs_pass or len(doc)!=5 or any(p.rotation for p in doc):
        return None
    cover,table,montage=(doc[i] for i in (0,1,3))
    a,b,c=map(_text,(cover,table,montage))
    if not (all(_SOURCE in x for x in (a,b,c)) and "bookshelf plans" in a
            and "part qty length width thickness" in b and "build it step by step" in c):
        return None
    body=re.search(r"shown: bookshelf (\d+) x (\d+) mm",a)
    deep=re.search(r"depth: \d+ to \d+ mm \((\d+) in the cut list",a)
    if not (body and deep):
        return None
    w,h=map(int,body.groups())
    d=int(deep[1])
    try:
        parts=_rows(table)
    except (ValueError,ZeroDivisionError):
        return None
    if not parts:
        return None
    (ah,aw,at),(bh,bd,bt),(cw,cd,ct),(dw,dh,dt)=(parts[k]["size_mm"] for k in "ABCD")
    if not (w==aw==cw+2*bt and h==bh and d==bd+at and bd==cd and dw==cw and ct==dt==bt
            and 0<dh<ah<h and ah+dh==h
            and "the top, the bottom and the shelves between the sides" in c
            and "back over the back edges" in c):
        return None
    return {"overall_mm":(w,d,h),"cut_rows":parts,"source_pages":(1,2,4),
            "horizontal_shelf_start_mm":bt,"shelf_positions_mm":[],
            "technical_export_allowed":False,"pieces":[]}


def entries(doc,page):
    if page not in (0,1) or doc.needs_pass or len(doc)!=5:
        return []
    cover=_text(doc[0])
    if not (_SOURCE in cover and "bookshelf plans" in cover):
        return []
    common={"label":"Estante uCAD — lista de corte","diagnostic":True,
            "bookcase_unverified":True,"draft":None,"focus":None}
    result=inspect(doc)
    if not result:
        return [{**common,"status":"Estante identificada • cotas não confirmadas",
                 "note":"Confira as unidades, a lista de corte e a montagem no PDF original. Nenhum SKP liberado."}]
    count=sum(p["quantity"] for p in result["cut_rows"].values())
    shelf=result["cut_rows"]["C"]["size_mm"]
    x=result["horizontal_shelf_start_mm"]
    return [{**common,"status":f"{count} chapas verificadas • montagem incompleta",
             "note":f"A lista (pág. 2) dá {shelf[0]} × {shelf[1]} × {shelf[2]} mm para "
                    f"tampo, base e prateleiras. A montagem (pág. 4) confirma encaixe entre as laterais, "
                    f"a {x} mm da face esquerda externa. Faltam as alturas das prateleiras e a posição "
                    "em profundidade do rodapé. Nenhum SKP liberado."}]
