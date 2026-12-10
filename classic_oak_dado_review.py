"""QA reader for the open-sided Classic Oak bookcase drawing.

Pair four printed vertical dimensions with the actual tops of the four slots.
Pixel/point distances identify references but never furnish a measurement.
"""
from fractions import Fraction
import re

import fitz
from inch_fixed_shelf_diagnostic import _inch
from shelf_review_export import save_placed_shelves


def _dark(c):
    return c is not None and max(c)<.25


def _geometry(page,view):
    slots, rails, guides, arrows = [],[],[],[]
    for path in page.get_drawings():
        r=path["rect"]
        if not view.contains(r):
            continue
        if path.get("color") is None and _dark(path.get("fill")):
            if 2<r.width<4 and 4<r.height<7:
                arrows.append(r)
            continue
        if not _dark(path.get("color")) or path.get("fill") is not None:
            continue
        if len(path["items"])==3 and r.width>40 and 3<r.height<6:
            slots.append(r)
        if r.width<.035 and r.height>2:
            rails.append(r)
        if r.height<.035 and r.width>=4:
            guides.append(r)
    return slots, rails, guides, arrows


def _slots_from_print(page,view):
    slots,rails,guides,arrows=_geometry(page,view)
    if len(slots)!=4 or max(r.x1 for r in slots)-min(r.x1 for r in slots)>.1:
        return None
    end=slots[0].x1
    row=[(fitz.Rect(w[:4]),_inch(w[4])) for w in page.get_text("words",clip=view)]
    out=[]
    baselines=[]
    for i,slot in enumerate(sorted(slots,key=lambda r:r.y0)):
        matches=[]
        for g in guides:
            if not 0<g.x0-end<2 or abs(g.y0-slot.y0)>.3:
                continue
            for a in arrows:
                x=(a.x0+a.x1)/2
                if not g.x0+3<x<=g.x1+.1 or abs(a.y1-g.y0)>.4:
                    continue
                for top in guides:
                    if not 0<top.x0-end<2 or top.x1<x or not top.y0+7<g.y0:
                        continue
                    if not any(abs((p.x0+p.x1)/2-x)<.06 and abs(p.y0-top.y0)<.45
                               for p in arrows):
                        continue
                    strokes=[r for r in rails if abs(r.x0-x)<.06 and
                             top.y0-.1<=r.y0 and r.y1<=g.y0+.15]
                    for box,value in row:
                        if not value or abs((box.x0+box.x1)/2-x)>(1.6 if i==0 else .35):
                            continue
                        if i==0:
                            linked=-2.5<=top.y0-box.y1<1 and any(r.y0<top.y0+5 and r.y1>g.y0-6 for r in strokes)
                        else:
                            linked=(any(abs(r.y1-box.y0)<1 for r in strokes) and
                                    any(abs(r.y0-box.y1)<2 and 0<=g.y0-r.y1<5 for r in strokes))
                        if linked:
                            matches.append((value,top.y0))
        if len(set(matches))!=1:
            return None
        value,top=matches[0]
        out.append(value)
        baselines.append(top)
    if len(set(baselines))!=1 or any(a>=b for a,b in zip(out,out[1:])):
        return None
    return tuple(out)


def inspect(doc, page_index, view):
    if page_index<1 or doc.needs_pass or not page_index<len(doc):
        return None
    page=doc[page_index]
    if page.rotation or view.is_empty or not page.rect.contains(view):
        return None
    text=page.get_text()
    directions=" ".join(doc[page_index-1].get_text().casefold().split())
    if not all(tag in text for tag in ("(Inside View)","MATERIAL LIST  (Bookcase)","MATERIAL LIST  (Jig)")):
        return None
    if not all(tag in directions for tag in (
        'shelf dadoes must stop 1" from the front edges',
        'overall depth should be 3/8"', "flush with the back edges",
        "23/32", "measure your plywood thickness")):
        return None
    section=text.split("MATERIAL LIST  (Bookcase)",1)[1].split("MATERIAL LIST  (Jig)",1)[0]
    dimensions={}
    for name,count in (("Legs",4),("Shelves",4)):
        vals=re.findall(rf"{name} \({count}\)\s*([^\n]+)",section)
        if len(vals)!=1:
            return None
        row=tuple(_inch(v) for v in vals[0].strip().split(" x "))
        if len(row)!=3 or any(v is None or v<=0 for v in row):
            return None
        dimensions[name]=row
    t,d,w=dimensions["Shelves"]
    side_t,_,overall_h=dimensions["Legs"]
    from_top=_slots_from_print(page,view)
    if not from_top or from_top[-1]+t>=overall_h or side_t<=Fraction(3,8):
        return None
    mm=lambda f:f*Fraction(127,5)
    return {"nominal_size_mm":tuple(map(mm,(w,d,t))),"nominal_dado_top_heights_mm":tuple(
        mm(overall_h-offset) for offset in reversed(from_top)),
        "left_offset_mm":mm(side_t-Fraction(3,8)),"front_offset_mm":mm(1),
        "leg_height_mm":mm(overall_h), "actual_thickness_confirmed":False,"technical_export_allowed":False}


def locate_side_view(page):
    """Derive the known diagram region from its two-line title, not page origin."""
    title=page.search_for("Side Panel")
    subtitle=page.search_for("(Inside View)")
    if len(title)!=1 or len(subtitle)!=1:
        return None
    a,b=title[0],subtitle[0]
    if abs(a.x0-b.x0)>.5 or not -2 <= b.y0-a.y1 <= 2:
        return None
    view=fitz.Rect(b.x0-11.76,b.y1-.02,b.x0+144,b.y1+287)
    return view if page.rect.contains(view) else None


def entries(doc,page_index,full_text):
    if (not full_text or len(full_text)>12000 or "(Inside View)" not in full_text
            or "MATERIAL LIST  (Bookcase)" not in full_text or "MATERIAL LIST  (Jig)" not in full_text):
        return []
    view=locate_side_view(doc[page_index])
    try:
        report=inspect(doc,page_index,view) if view else None
    except (OSError,RuntimeError,ValueError):
        report=None
    common={"label":"Estante Classic Oak — quatro encaixes","diagnostic":True,
            "bookcase_unverified":True,"draft":None,"focus":None}
    if not report:
        return [{**common,"status":"Vista encontrada • encaixes não confirmados",
                 "note":"Confira a vista lateral completa, as linhas de cota e a página anterior de montagem. Nenhum SKP liberado."}]
    def fmt(mm):
        return f"{float(mm):.4f}".rstrip("0").rstrip(".").replace(".",",")
    heights=" / ".join(map(fmt,report["nominal_dado_top_heights_mm"]))
    t=fmt(report["nominal_size_mm"][2])
    return [{**common,"classic_oak_dado_review":True, "dado_review_answers":report,
             "status":"Quatro encaixes lidos • espessura real pendente",
             "note":f"O topo cotado dos quatro encaixes fica a {heights} mm da base das pernas. "
                    f"Recuo frontal de {fmt(report['front_offset_mm'])} mm e posição lateral de "
                    f"{fmt(report['left_offset_mm'])} mm. O compensado de {t} mm é nominal: confirme "
                    "a espessura real e se a face superior coincide com a linha cotada. Somente revisão."}]


def place_for_review(report, raw, *, top_aligned):
    if top_aligned is not True:
        raise ValueError("Confirme que a face superior de cada chapa coincide com o topo cotado do encaixe.")
    raw=raw.strip()
    if not re.fullmatch(r"[0-9]{1,2}(?:[.,][0-9]{1,5})?",raw):
        raise ValueError("Informe a espessura medida em mm, sem unidade.")
    actual=Fraction(raw.replace(",","."))
    w,d,nominal=report["nominal_size_mm"]
    tops=report["nominal_dado_top_heights_mm"]
    x,y=report["left_offset_mm"],report["front_offset_mm"]
    if (report.get("technical_export_allowed") is not False or len(tops)!=4 or
            min(w,d,nominal,x,y)<=0 or not 0<tops[0]<tops[-1]<report["leg_height_mm"]):
        raise ValueError("Os encaixes não estão integralmente confirmados.")
    if not 0<actual<=nominal or tops[0]<=actual or any(b-a<actual for a,b in zip(tops,tops[1:])):
        raise ValueError("A espessura informada não cabe no encaixe nominal.")
    return {"unit":"mm","overall_mm":[float(w),float(d),float(tops[-1]-tops[0]+actual)],
            "questions":[],"warnings":["Revisão, não fabricar. Espessura informada; sem elementos de apoio."],
            "pieces":[{"name":f"REVISAO NAO FABRICAR - Prateleira {i} - espessura informada",
                       "shape":"box","origin_mm":[float(x),float(y),float(top-actual)],
                       "size_mm":[float(w),float(d),float(actual)]} for i,top in enumerate(tops,1)]}


def save_review(folder, report, raw, *, top_aligned):
    return save_placed_shelves(folder,place_for_review(report,raw,top_aligned=top_aligned),
                               "Forma3D_REVISAO_NAO_FABRICAR_ClassicOak_4_prateleiras")
