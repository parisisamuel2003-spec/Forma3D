"""Attach validated dimension endpoints to nearby drawn contour strokes.

The output identifies strokes only, not face types, physical units, or parts.
Run only on a verified section crop and on evidence from the same crop.
"""
from dataclasses import dataclass
from math import isfinite

from native_dimension_lines import HorizontalEvidence, _ink


@dataclass(frozen=True)
class ContourEvidence:
    dimension: HorizontalEvidence
    left_x: float
    right_x: float


def _side(x, ordinate, marks, guides, edges):
    dots = {(cx, cy, r) for cx, cy, r in marks
            if abs(cx - x) <= .025 and abs(cy - ordinate) <= .025}
    if len(dots) != 1:
        return None
    cx, cy, radius = dots.pop()
    starts = {a for gx, a, b in guides
              if abs(gx - cx) <= .04 and abs(b - (cy - radius)) <= .10}
    if len(starts) != 1:
        return None
    end = starts.pop()
    limit = radius * 4.5
    possible = {round(ex, 2) for ex, top, bottom in edges
                if abs(ex - cx) <= radius * .45
                and min(bottom, end + limit) - max(top, end - limit) > .05}
    return next(iter(possible)) if len(possible) == 1 else None


def attach(page, scope, dimensions, *, paths=None):
    if (not dimensions or len(dimensions) > 80 or page.rotation
            or scope.is_empty or not page.rect.contains(scope)):
        return []

    marks, guides, edges = [], [], []
    for path in page.get_drawings() if paths is None else paths:
        box = path["rect"]
        ink = path.get("color")
        if (_ink(ink) and scope.contains(box) and .4 < box.width <= 4
                and abs(box.width - box.height) <= .1 * box.width
                and len(path["items"]) >= 4 and all(item[0] == "c" for item in path["items"])):
            marks.append(((box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2, box.width / 2))
        if (len(path["items"]) != 1 or path["items"][0][0] != "l"
                or box.width >= .03 or box.height < .4
                or not scope.x0 <= box.x0 <= scope.x1 or box.y0 > scope.y1 or box.y1 < scope.y0):
            continue
        if _ink(ink) and scope.contains(box):
            guides.append((box.x0, box.y0, box.y1))
        # Separate neutral vectors from colored annotations; do not attach to
        # black text, hatch polygons, leader arrows or dimension-guide ink.
        elif ink is not None and max(ink) <= .12 and box.height >= 4:
            edges.append((box.x0, max(box.y0, scope.y0), min(box.y1, scope.y1)))

    output = []
    for d in dimensions:
        if not isinstance(d, HorizontalEvidence) or not all(
            isfinite(x) for x in (d.left, d.right, d.ordinate)
        ) or not (
            scope.x0 <= d.left < d.right <= scope.x1 and scope.y0 <= d.ordinate <= scope.y1
        ):
            continue
        left, right = (_side(x, d.ordinate, marks, guides, edges) for x in (d.left, d.right))
        if left is not None and right is not None and left < right:
            output.append(ContourEvidence(d, left, right))
    return output
