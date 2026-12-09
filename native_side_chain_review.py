"""Evidence-only side-view dimension chain for sideways vector sheets."""
from collections import defaultdict
from decimal import Decimal
import re

import fitz

_NUM = re.compile(r"\d{1,4}(?:[,.]\d{1,3})?")
_SHELF_NOTE = re.compile(r"(?:E\s+)?(\d{1,3})\s*MM NAS PRATELEIRAS\.?", re.I)


def _red(color):
    return color and color[0]-max(color[1:]) >= .4


def _rows(page):
    for b in page.get_text("dict",flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in b.get("lines", ()):
            x,y = line["dir"]
            label = "".join(s["text"] for s in line["spans"]).strip()
            s = [t["color"] for t in line["spans"]]
            red = bool(s) and all(_red(((i>>16)/255,((i>>8)&255)/255,(i&255)/255)) for i in s)
            yield label.upper(),fitz.Rect(line["bbox"]),(round(x),round(y)),red


def _geometry(page):
    rails, guides, ticks, outlines = defaultdict(set), defaultdict(set), defaultdict(set), set()
    for d in page.get_drawings():
        c, items = d.get("color"), d["items"]
        if d.get("dashes") != "[] 0" or len(items) != 1 or items[0][0] != "l":
            continue
        x,y,x1,y1 = (round(v,2) for v in d["rect"])
        if _red(c):
            if y1-y <= .03 and x1-x >= 1:
                rails[y].add((x,x1))
            if x1-x <= .03 and y1-y >= 4:
                guides[y].add((x,y1))
            if 0.65 <= x1-x <= 2.2 and .65 <= y1-y <= 2.2:
                a,b = sorted(items[0][1:],key=lambda p:p.x)
                if a.y > b.y:
                    ticks[round(b.y,2)].add(round(b.x,2))
        elif c and max(c)-min(c) < .02 and max(c) < .98 and x1-x <= .03 and y1-y >= 18:
            outlines.add((x,y,y1))
    return rails,guides,ticks,outlines


def _dec(s):
    return Decimal(s.replace(",", "."))


def read(page):
    if page.rotation:
        return []
    rows = list(_rows(page))
    side = [r for s,r,d,_ in rows if s == "VISTA LATERAL" and d == (0,-1)]
    if len(side) != 1:
        return []
    note = {int(m[1]) for s,_,d,_ in rows if d == (0,-1) and (m:=_SHELF_NOTE.fullmatch(s))}
    if len(note) != 1:
        return []
    captions = [(s,r) for s,r,d,red in rows if d == (-1,0) and red and _NUM.fullmatch(s)]
    view = side[0]
    rails,guides,ticks,outlines = _geometry(page)
    results = []
    for y, spans in rails.items():
        # Caption beside the section and rail immediately above it.
        if not 0 < view.y0-y <= 34:
            continue
        cuts = sorted((x,end) for x,end in guides[y] if x in ticks[y] and x < view.x0)
        if not 8 <= len(cuts) <= 22 or len(cuts)%2:
            continue
        if len({e for _,e in cuts}) != 1:
            continue
        positions = [x for x,_ in cuts]
        span = positions[-1]-positions[0]
        if not .4*span <= view.x0-positions[0] <= 1.15*span:
            continue
        # Inner shelf face pairs must coincide with the extension guides.
        inner = positions[2:-2]
        end = cuts[0][1]
        tracks = [{(a,b) for xx,a,b in outlines if abs(xx-x)<=.06 and 0<a-end<=10}
                  for x in inner]
        if not tracks or len(set.intersection(*tracks)) != 1:
            continue
        labels = []
        for a,b in zip(positions,positions[1:]):
            if not any(x <= a+.06 and xx >= b-.06 and a-x <= 4 and xx-b <= 4
                       for x,xx in spans):
                break
            hits = [s for s,r in captions if r.y0 <= y <= r.y1
                     and abs((r.x0+r.x1-a-b)/2) <= .8]
            if len(hits)!=1:
                break
            labels.append(hits[0])
        if len(labels) != len(positions)-1:
            continue
        numbers = list(map(_dec,labels))
        if min(numbers) <= 0 or max(numbers[::2]) >= min(numbers[1::2]):
            continue
        overall = [s for yy,segs in rails.items() if 5 < y-yy < 22
                   and {positions[0],positions[-1]} <= ticks[yy]
                   and any(x <= positions[0] and xx >= positions[-1] for x,xx in segs)
                   for s,r in captions if r.y0 <= yy <= r.y1
                   and abs((r.x0+r.x1-positions[0]-positions[-1])/2) <= .8]
        if len(overall) != 1 or sum(numbers) != _dec(overall[0]):
            continue
        results.append({"side_chain_printed":tuple(labels),"overall_printed":overall[0],
                        "shelf_thickness_printed":tuple(labels[2:-2:2]),
                        "shelf_note_mm":next(iter(note)),"unit":None,
                        "focus_box":(positions[0],y-23,view.x1,view.y1)})
    return results if len(results) == 1 else []

def entries(page):
    result = []
    for row in read(page):
        values = ", ".join(row["shelf_thickness_printed"])
        focus = [v/axis for v,axis in zip(row["focus_box"],(page.rect.width,page.rect.height)*2)]
        result.append({
            "label":"Vista lateral - conferir espessura das prateleiras",
            "focus":focus,
            "status":"Cotas e nota de espessura precisam de conferência",
            "note":f"A cadeia indica {values} nas chapas internas; "
                   f"a nota especifica {row['shelf_note_mm']} mm para prateleiras. "
                   "Confirme a unidade das cotas e a espessura a usar antes de modelar. "
                   "Nenhuma peça foi criada.",
            "draft":None,
        })
    return result
