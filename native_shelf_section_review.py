"""Trace shelf callouts and depth dimensions in a selected section of a PDF.

Offered as evidence only: no width, placement, or manufacturing model.
"""
from decimal import Decimal
import re

import fitz

from native_plan_elevation_review import _text

_SHELF = re.compile(r"PRATELEIRA\s+EM\s+(?:MDF|MDP)\b[^\n]*")
_THICKNESS = re.compile(r"ESP\.?\s*(\d{1,2}(?:[.,]\d{1,2})?)\s*(MM|CM)")
_NUMBER = re.compile(r"\d{1,2}(?:[.,]\d{1,3})?")


def _millimeters(text, factor):
    return Decimal(text.replace(",", "."))*factor


def _orange(color):
    return color and color[0] > .8 and .45 < color[1] < .8 and color[2] < .65


def _geometry(page, scope):
    black, blue, leaders, tips = [], [], [], []
    for path in page.get_drawings():
        r = path["rect"]
        if not scope.contains(r) or path.get("dashes") != "[] 0":
            continue
        c, fill, items = path.get("color"), path.get("fill"), path["items"]
        if _orange(c):
            if _orange(fill) and 1 <= r.width <= 8 and 1 <= r.height <= 8:
                tips.append(r)
            elif (r.width >= 20 and r.height < .03
                  and all(i[0] == "l" for i in items)
                  and all(a[2] == b[1] for a,b in zip(items,items[1:]))
                  and all(i[1].x < i[2].x for i in items)):
                leaders.append(r)
        elif c and len(items) == 1 and items[0][0] == "l":
            if max(c) <= .1:
                black.append(r)
            elif c[2]-max(c[0],c[1]) >= .16:
                blue.append(r)
    return black,blue,leaders,tips


def _shelf_edges(black, tip):
    edges = set()
    horizontal = [r for r in black if r.height < .03 and r.width >= 18
                  and 0 < tip.x0-r.x1 <= 8 and tip.y0-7 <= r.y0 <= tip.y1+7]
    for top in horizontal:
        for bottom in horizontal:
            if not (1 <= bottom.y0-top.y0 <= 7 and top.y0 < tip.y1 and bottom.y0 > tip.y0):
                continue
            if abs(top.x0-bottom.x0) > .08 or abs(top.x1-bottom.x1) > .08:
                continue
            if any(r.width < .03 and abs(r.x0-top.x1) <= .1
                   and abs(r.y0-top.y0) <= .1 and abs(r.y1-bottom.y0) <= .1 for r in black):
                edges.add(tuple(round(v,2) for v in (top.x0,top.y0,top.x1,bottom.y0)))
    return edges


def _depth(box, blue, labels):
    x0,y0,x1,_ = box
    results = set()
    for rail in blue:
        y = rail.y0
        if not (rail.height < .03 and 1 <= y0-y <= 6
                and 1 <= x0-rail.x0 <= 5 and 1 <= rail.x1-x1 <= 5):
            continue
        if not all(any(2 <= r.width <= 9 and 2 <= r.height <= 9
                       and abs((r.x0+r.x1)/2-x) <= .2 and abs((r.y0+r.y1)/2-y) <= .22
                       for r in blue) for x in (x0,x1)):
            continue
        results.update(text for text,r in labels if _NUMBER.fullmatch(text)
                       and 0 <= y-r.y1 <= 4 and abs((r.x0+r.x1-x0-x1)/2) <= 3)
    return next(iter(results)) if len(results) == 1 else None


def read(page, scope):
    if page.rotation or scope.is_empty or not page.rect.contains(scope):
        return []
    records = list(_text(page))
    units = {text for text,_ in records if text.startswith("COTAS EM ")}
    if units != {"COTAS EM METROS"}:
        return []
    labels = [(text, box) for text,box in records if scope.contains(box)]
    black, blue, leaders, tips = _geometry(page,scope)
    found = {}
    for title, row in labels:
        if not _SHELF.fullmatch(title):
            continue
        thick = [(match, box) for text,box in labels if (match:=_THICKNESS.fullmatch(text))
                 and 0 <= box.y0-row.y1 <= 5 and abs(box.x1-row.x1) <= 2]
        if len(thick) != 1:
            continue
        match, note = thick[0]
        anchors = [r for r in leaders if abs(r.x1-note.x1) <= 2
                   and 0 <= r.y0-note.y1 <= 5 and r.x0 < row.x0-5]
        if len(anchors) != 1:
            continue
        anchor = anchors[0]
        pieces = [r for r in tips if abs(r.x1-anchor.x0) <= 7
                  and r.x0 < anchor.x0 and r.y0-.12 <= anchor.y0 <= r.y1+.12]
        if not pieces:
            continue
        tip = fitz.Rect(min(r.x0 for r in pieces),min(r.y0 for r in pieces),
                        max(r.x1 for r in pieces),max(r.y1 for r in pieces))
        if not (3 <= tip.width <= 8 and 3 <= tip.height <= 8):
            continue
        shelves = _shelf_edges(black,tip)
        if len(shelves) != 1:
            continue
        box, = shelves
        printed = _depth(box,blue,labels)
        if printed is None:
            continue
        depth = _millimeters(printed,1000)
        thickness = _millimeters(match[1],10 if match[2] == "CM" else 1)
        if not (75 <= depth <= 1600 and 3 <= thickness <= 80 and depth > 2*thickness):
            continue
        evidence = {"depth_mm": float(depth), "thickness_mm": float(thickness),
                    "width_mm": None, "section_trace": box}
        if box in found and found[box] != evidence:
            found[box] = None
        else:
            found[box] = evidence
    return [v for _,v in sorted(found.items(),key=lambda item:item[0][1]) if v is not None]
