"""Read catalog formulas for 561H without mistaking a nominal size for position."""
from decimal import Decimal, InvalidOperation
import re


def _norm(s):
    return " ".join(s.lower().replace("–", "-").replace("−", "-").split())


def _number(value):
    if isinstance(value, bool):
        raise ValueError("Informe medidas em milímetros.")
    try:
        value = Decimal(str(value).strip().replace(",", "."))
    except InvalidOperation as exc:
        raise ValueError("Informe medidas em milímetros.") from exc
    if not value.is_finite() or not 0 < value <= 3000:
        raise ValueError("Cota fora do intervalo de revisão.")
    return value


def inspect(page):
    """Recognize a scoped 561H Portuguese page, with its own terms and table."""
    if page.rotation:
        return None
    blocks = [(b[:4], _norm(b[4])) for b in page.get_text("blocks") if b[6]==0]
    text = " ".join(t for _, t in blocks)
    if not all(k in text for k in ("561h - técnica do encaixe", "tip-on integrado",
                                    "skw largura livre da gaveta", "lw largura livre do armário",
                                    "skl comprimento da gaveta", "iskl comprimento da gaveta interna",
                                    "x espessura frontal")):
        return None
    widths = [(b, m) for b,t in blocks if (m:=re.fullmatch(
        r"skw\s*=\s*lw\s*-\s*(\d+)\s*\+([\d.,]+)\s*-([\d.,]+)", t))]
    lengths = [(b,m) for b,t in blocks if (m:=re.fullmatch(r"skl\s*=\s*nl\s*-\s*(\d+)",t))]
    inner = [b for b,t in blocks if re.fullmatch(r"iskl\s*=\s*skl\s*\+\s*x(?:\s+x)?",t)]
    headers = [b for b,t in blocks if t in ("nl (mm)", "nominal nl (mm)")]
    if not (len(widths)==len(lengths)==len(inner)==len(headers)==1):
        return None
    wb, w=widths[0]
    lb, l=lengths[0]
    hx, hy, hw, hb=headers[0]
    ns = sorted((b[1], int(t)) for b,t in blocks if re.fullmatch(r"\d{3}",t)
                and b[1]>hb and hx-8 <= (b[0]+b[2])/2 <= hw+8)
    values = tuple(n for _,n in ns)
    # Scope tightly to the catalog family, not to page number or filename.
    if not (5 <= len(values)<=20 and tuple(sorted(set(values)))==values and
            150<=values[0]<=values[-1]<=800 and
            w.groups()==("42","0.0","1.5") and l[1]=="10"):
        return None
    return {"page":page.number+1,"model":"561H","unit":"mm","nominal_options_mm":values,
            "width_rule":{"subtract_mm":42,"tolerance_mm":(-1.5,0)},
            "length_rule":{"subtract_mm":10},
            "proof_boxes_pt":{"width":wb,"length":lb,"inner_length":inner[0]},
            "technical_export_allowed":False}


def review(evidence, *, opening_width_mm, nominal_runner_length_mm,
           front_thickness_mm=None):
    """Use confirmed job inputs, never measurements from the image's scale."""
    if not evidence or evidence.get("model")!="561H" or evidence.get("unit")!="mm":
        raise ValueError("O catálogo não confirmou esta configuração.")
    width, nominal = map(_number, (opening_width_mm, nominal_runner_length_mm))
    if nominal not in evidence["nominal_options_mm"]:
        raise ValueError("Comprimento nominal não listado para esta corrediça.")
    upper=width-evidence["width_rule"]["subtract_mm"]
    lower=upper+Decimal(str(evidence["width_rule"]["tolerance_mm"][0]))
    length=nominal-evidence["length_rule"]["subtract_mm"]
    if lower<=0 or length<=0:
        raise ValueError("O vão informado não comporta a regra de referência.")
    inner = None if front_thickness_mm is None else length+_number(front_thickness_mm)
    return {"drawer_clear_width_mm":(float(lower),float(upper)),
            "drawer_length_mm":float(length),
            "inner_drawer_length_mm":None if inner is None else float(inner),
            "drawer_outer_width_mm":None,"box_origin_mm":None,
            "technical_export_allowed":False}
