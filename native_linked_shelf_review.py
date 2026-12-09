"""Connect a shelf section to a dimensioned plan via printed cut markers."""
import re

import fitz

from native_plan_elevation_review import _text
from native_shelf_section_review import read

_DETAIL = re.compile(r"DETALHE\s+(\d+)\s*:\s*(.+)")
_CUT = re.compile(r"CORTE\s+([A-Z])\1")


def _same(a, b):
    return abs(a.x-b.x) <= .2 and abs(a.y-b.y) <= .2


def _touches(point, edges):
    for _,a,b in edges:
        v = b-a
        norm = v.x*v.x+v.y*v.y
        if not norm:
            continue
        u = max(0.,min(1.,((point.x-a.x)*v.x+(point.y-a.y)*v.y)/norm))
        if point.distance_to(a+v*u) <= .2:
            return True
    return False


def _marked_cut(page, plan, letters, letter):
    lines, rings = [], []
    letters = [box for text,box in letters if text == letter]
    for path in page.get_drawings():
        if (path.get("color") != (0.,0.,0.) or path.get("dashes") != "[] 0"
                or path.get("fill") is not None):
            continue
        r, edges = path["rect"], path["items"]
        if not edges or any(e[0] != "l" for e in edges):
            continue
        if (len(edges) == 1 and r.height <= .2
                and plan.y0 < r.y0 < r.y1+.01 < plan.y1
                and r.x0 < plan.x0 < plan.x1 < r.x1):
            lines.append(sorted(edges[0][1:], key=lambda point: point.x))
        if (7 <= r.width <= 19 and .9 <= r.height/r.width <= 1.1
                and len(edges) >= 12 and sum(r.contains(box) for box in letters) == 1
                and all(_same(a[2],b[1]) for a,b in zip(edges,edges[1:]+edges[:1]))):
            if r.x1 < plan.x0 or r.x0 > plan.x1:
                rings.append((r, edges))
    matches = []
    for a,b in lines:
        left = [edges for r,edges in rings if 0 < plan.x0-r.x1 < plan.width
                and abs(r.x1-a.x) <= .2 and _touches(a,edges)]
        right = [edges for r,edges in rings if 0 < r.x0-plan.x1 < plan.width
                 and abs(r.x0-b.x) <= .2 and _touches(b,edges)]
        if len(left) == len(right) == 1:
            matches.append((a,b))
    return len(matches) == 1


def read_linked(page, envelope):
    """Identify section context, not shelf position or size from page scale."""
    text = list(_text(page))
    plan = fitz.Rect(envelope["plan_contour"])
    titles = [(m[1],m[2],box) for line,box in text if (m:=_DETAIL.fullmatch(line))]
    out = []
    for code,name,box in titles:
        m = _CUT.fullmatch(name)
        if not m or code != envelope["detail"] or box.y0 <= plan.y1:
            continue
        if sum(c==code and n==name for c,n,_ in titles) != 1:
            continue
        if not _marked_cut(page,plan,text,m[1]):
            continue
        # Bound the review to the section's column in a row of detail captions.
        peers = [r for _,_,r in titles if r != box and abs(r.y0-box.y0) <= 2]
        left = [r.x1 for r in peers if r.x1 < box.x0]
        right = [r.x0 for r in peers if r.x0 > box.x1]
        if not left or not right or len(peers) != len(left)+len(right):
            continue
        x0, x1 = (max(left)+box.x0)/2, (min(right)+box.x1)/2
        above = [r.y1 for _,_,r in titles if r.y1 < box.y0-2 and r.x1 > x0 and r.x0 < x1]
        if not above:
            continue
        scope = fitz.Rect(x0,max(above),x1,box.y0)
        out.extend(dict(item,detail=code,cut_views=[name.lower()])
                   for item in read(page,scope))
    return out
