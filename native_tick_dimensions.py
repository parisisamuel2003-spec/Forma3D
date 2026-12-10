"""Associate centered PDF text with red slash-ended horizontal dimension lines.

This diagnostic emits printed values and portable page locations, not units,
part ownership, mounting coordinates or exportable geometry.
"""
from collections import defaultdict
from dataclasses import dataclass
import re

import fitz


@dataclass(frozen=True)
class Dimension:
    printed: str
    left: float
    right: float
    y: float


def _number_boxes(page, region):
    flags = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
    for b in page.get_text("dict", clip=region, flags=flags)["blocks"]:
        for line in b.get("lines", ()):
            x, y = line["dir"]
            spans = line["spans"]
            label = "".join(s["text"] for s in spans).strip()
            box = fitz.Rect(line["bbox"])
            if (x > .99 and abs(y) < .03 and all(s["color"] == 0 for s in spans)
                    and re.fullmatch(r"[0-9]{1,3},[0-9]{2}", label) and region.contains(box)):
                yield label, box


def _vectors(page, region):
    for d in page.get_drawings():
        c = d["color"]
        if not (c and len(c) == 3 and c[0] > .75 and max(c[1:]) < .2
                and d.get("dashes") == "[] 0" and region.contains(d["rect"])):
            continue
        for item in d["items"]:
            if item[0] == "l":
                _, p, q = item
                yield p.x, p.y, q.x, q.y


def extract(page, region=None):
    """Return isolated label-to-rail matches within the supplied review area."""
    if region is None:
        region = page.rect
    if page.rotation or region.is_empty or not page.rect.contains(region):
        return []
    rails, verticals, ticks = set(), [], []
    for x1, y1, x2, y2 in _vectors(page, region):
        dx, dy = abs(x2-x1), abs(y2-y1)
        if dy <= .02 and dx >= 1:
            rails.add(tuple(round(v, 3) for v in
                            (min(x1,x2), max(x1,x2), (y1+y2)/2)))
        elif dx <= .02 and dy >= 1:
            verticals.append(((x1+x2)/2, min(y1,y2), max(y1,y2)))
        elif 1 <= dx <= 10 and abs(dx-dy) <= .06:
            ticks.append(((x1+x2)/2, (y1+y2)/2))

    def endpoint(x, y):
        return (any(abs(x-u) <= .06 and abs(y-v) <= .06 for u,v in ticks)
                and any(abs(x-u) <= .06 and a-.06 <= y <= b+.06
                        for u,a,b in verticals))

    labels = list(_number_boxes(page, region))
    associated = defaultdict(list)
    for left,right,y in sorted(rails, key=lambda r: (r[2], r[0], r[1])):
        if not (endpoint(left,y) and endpoint(right,y)):
            continue
        midpoint = (left+right)/2
        # Do not accidentally skip a real subdivision within a chain.
        if any(left+.06 < x < right-.06 and abs(y-v) <= .06 and endpoint(x,y)
               for x,v in ticks):
            continue
        for i, (label, box) in enumerate(labels):
            if (0 <= y-box.y1 <= .6*box.height and
                    abs(midpoint-(box.x0+box.x1)/2) <= max(.8, .1*box.width)):
                associated[(left,right,y)].append(i)
    used = defaultdict(int)
    for indices in associated.values():
        for i in indices:
            used[i] += 1
    return [Dimension(labels[ids[0]][0], *key) for key, ids in associated.items()
            if len(ids) == 1 and used[ids[0]] == 1]
