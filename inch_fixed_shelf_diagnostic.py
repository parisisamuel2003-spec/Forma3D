"""Review nominal fixed shelf cut and fit from the Kreg bookcase PDF."""
from decimal import Decimal
from fractions import Fraction
import re


def _inch(field):
    field=field.strip().replace("⁄","/")
    m=re.fullmatch(r'(\d{1,5})(?:\s+(\d{1,2}))?(?:/(\d{1,2}))?"\*?',field)
    if not m:
        return None
    body,numerator,denominator=m.groups()
    if denominator is None:
        return Fraction(body) if numerator is None else None
    den=int(denominator)
    if den not in (2,4,8,16,32,64):
        return None
    splits=[(int(body),int(numerator))] if numerator else [(int(body[:i] or "0"),int(body[i:]))
                                                            for i in range(len(body)) if not body[i:].startswith("0")]
    possible={whole+Fraction(num,den) for whole,num in splits if 0<num<den}
    return next(iter(possible)) if len(possible)==1 else None


def _text(page):
    return " ".join(page.get_text().casefold().split())


def inspect(doc,page):
    if doc.needs_pass or len(doc)!=6 or page not in (1,2) or doc[1].rotation or doc[2].rotation:
        return None
    table,montage=doc[1],doc[2]
    table_text=_text(table)
    assembly=_text(montage).replace("’","'").replace("‘","'")
    if not ("www.kregtool.com" in table_text and "parts to cut part qty. description length width thickness" in table_text
            and "4 shelves" in table_text and "top and bottom shelves (parts 'b')" in assembly
            and "attach shelves flush with front of the side" in assembly
            and "3/4\" spacing allows for the back" in assembly
            and "as shown at your desired positions" in assembly
            and 'cutting 2 shelves 1/16" shorter' in table_text
            and "looser fit on the adjustable shelves" in table_text):
        return None
    result={}
    for code,name,qty in (("A","Sides",2),("B","Shelves",4),("H","Back Panel",1)):
        rows=re.findall(fr"(?m)^{code}\s*\n\s*{qty}\s*\n\s*{name}\s*\n([^\n]+)\n([^\n]+)\n([^\n]+)",table.get_text())
        if len(rows)!=1:
            return None
        dims=tuple(map(_inch,rows[0]))
        if any(x is None or not 0<x<200 for x in dims):
            return None
        result[code]=dims
    sh,sd,st=result["A"]
    w,d,t=result["B"]
    bh,bw,bt=result["H"]
    if not (bh==sh and bw==w and t==st==bt==Fraction(3,4) and d+bt==sd):
        return None
    mm=lambda n:n*Fraction(127,5)
    return {"fixed_size_mm":tuple(mm(n) for n in (w,d,t)),"fixed_count":2,
            "adjustable_suggested_width_mm":mm(w-Fraction(1,16)),
            "front_offset_from_side_mm":0,"left_offset_from_outside_mm":mm(st),
            "fixed_heights_mm":(),"technical_export_allowed":False}


def _fmt(v):
    return str(Decimal(v.numerator)/Decimal(v.denominator)).replace(".",",")


def entries(doc,page):
    result=inspect(doc,page)
    if not result:
        return []
    w,d,t=map(_fmt,result["fixed_size_mm"])
    alt=_fmt(result["adjustable_suggested_width_mm"])
    x=_fmt(result["left_offset_from_outside_mm"])
    return [{"label":"Estante Kreg — prateleiras fixas","diagnostic":True,
             "bookcase_unverified":True,"draft":None,"focus":None,
             "status":"Lista e alinhamento confirmados • alturas ainda não definidas",
             "note":f"Duas peças fixas de {w} × {d} × {t} mm (pág. 2). Encaixam a {x} mm da "
                    f"lateral externa e rentes à frente das laterais (pág. 3), não à frente da moldura. "
                    f"Para as duas ajustáveis, a lista apenas recomenda reduzir a largura a {alt} mm. "
                    "O plano deixa as alturas a escolher; informe as posições das duas fixas ou localize "
                    "uma vista com essas cotas. Nenhum SKP liberado."}]
