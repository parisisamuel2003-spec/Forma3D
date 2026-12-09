"""Read vector labels on blue marked dimensions that reach a closed contour.

A verified contour and guide chain are evidence for review, not a part model.
Only axis-aligned closed neutral rectangular outlines are supported.
"""
import re

import fitz


def read(page, scope, *, horizontal=False):
    if page.rotation or scope.is_empty or not page.rect.contains(scope):
        return []
    # Rotate a top dimension into the same geometry as a left dimension.
    transform = fitz.Matrix(0, -1, 1, 0, 0, page.rect.width) if horizontal else fitz.Matrix(1, 1)
    minimum = 35 if horizontal else 90
    blue, outlines = [], set()
    for path in page.get_drawings():
        if not scope.contains(path["rect"]) or path.get("dashes") != "[] 0":
            continue
        c = path.get("color")
        if not c:
            continue
        for item in path["items"]:
            if c[2] - max(c[0], c[1]) >= .16 and .1 <= (path.get("width") or 0) <= 1:
                if item[0] == "l":
                    blue.append((item[1] * transform, item[2] * transform))
            elif max(c) <= .1 and len(path["items"]) == 1 and item[0] in ("re", "qu"):
                r = path["rect"]
                if item[0] == "qu":
                    quad = item[1]
                    corners = {(round(x, 2), round(y, 2))
                               for x in (r.x0,r.x1) for y in (r.y0,r.y1)}
                    actual = {(round(q.x, 2), round(q.y, 2)) for q in quad}
                    if not quad.is_convex or actual != corners:
                        continue
                r = r * transform
                if r.width >= 10 and r.height >= minimum-15:
                    outlines.add(tuple(round(v, 2) for v in r))
    labels = []
    for b in page.get_text("dict", clip=scope,
                           flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in b.get("lines", ()):
            dx, dy = line["dir"]
            text = "".join(s["text"] for s in line["spans"]).strip()
            screen_dx = dx*transform.a + dy*transform.c
            screen_dy = dx*transform.b + dy*transform.d
            if abs(screen_dx) <= .04 and screen_dy < -.99 and re.fullmatch(r"\d{1,4}(?:[.,]\d{1,3})?", text):
                r = fitz.Rect(line["bbox"])
                if scope.contains(r):
                    labels.append((text, r * transform))

    def reaches(x, y, border_x):
        # The fixed PDF gap is a drafting break, never a converted dimension.
        def connects(a, b):
            lo, hi = sorted((a.x,b.x))
            gap = border_x-hi if border_x > x else lo-border_x
            return (abs(a.y-y) < .15 and abs(b.y-y) < .15
                    and lo+.3 <= x <= hi-.3 and -.04 <= gap <= 4.2)
        has_guide = any(connects(a,b) for a,b in blue)
        has_tick = any(2 <= abs(a.x-b.x) <= 10 and 2 <= abs(a.y-b.y) <= 10
                       and abs((a.x+b.x)/2-x) <= .25 and abs((a.y+b.y)/2-y) <= .25
                       for a,b in blue)
        return has_guide and has_tick

    results = set()
    for a,b in blue:
        if abs(a.x-b.x) > .06 or abs(a.y-b.y) < minimum:
            continue
        x = (a.x+b.x)/2
        y0,y1 = sorted((a.y,b.y))
        for_label = [(v,r) for v,r in labels if -.1 <= x-r.x1 <= 3
                     and abs((r.y0+r.y1-y0-y1)/2) <= 2.5]
        if len(for_label) != 1:
            continue
        matches = set()
        for box in outlines:
            if not (0 <= box[1]-y0 <= 5 and 0 <= y1-box[3] <= 5):
                continue
            border = box[0] if box[0]-x > 8 else box[2] if x-box[2] > 8 else None
            if border is not None and reaches(x,box[1],border) and reaches(x,box[3],border):
                matches.add(box)
        if len(matches) == 1:
            results.add((for_label[0][0], round(x,2), next(iter(matches))))
    if horizontal:
        return [{"printed": label, "axis_y": x,
                 "contour": tuple(round(v, 2) for v in (fitz.Rect(box)*~transform))}
                for label,x,box in sorted(results)]
    return [{"printed": label, "axis_x": x, "contour": box} for label,x,box in sorted(results)]
