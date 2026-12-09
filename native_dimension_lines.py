"""Read printed labels on horizontal vector dimensions with circular dots.

Coordinates link text to drawn evidence only. Results contain no units,
converted dimensions, part ownership or sufficient evidence to export.
"""
from collections import defaultdict
from dataclasses import dataclass
import re

import fitz


@dataclass(frozen=True)
class HorizontalEvidence:
    printed: str
    left: float
    right: float
    ordinate: float


def _ink(rgb):
    # Limit this diagnostic to the red circular-point drafting convention.
    return rgb is not None and len(rgb) == 3 and rgb[0] >= .35 and rgb[0] - max(rgb[1:]) >= .20


def _rgb(n):
    return tuple(((n >> i) & 255) / 255 for i in (16, 8, 0))


def _captions(page, scope):
    for block in page.get_text(
        "dict", clip=scope, flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
    )["blocks"]:
        for line in block.get("lines", ()):
            dx, dy = line["dir"]
            if dx < .99 or abs(dy) > .04 or not all(_ink(_rgb(s["color"])) for s in line["spans"]):
                continue
            label = "".join(s["text"] for s in line["spans"]).strip()
            if re.fullmatch(r"\d{1,4}(?:[,.]\d{1,3})?", label):
                box = fitz.Rect(line["bbox"])
                if scope.contains(box):
                    yield label, box


def extract(page, scope, *, paths=None):
    """Return unambiguous lines inside an independently verified view crop."""
    if page.rotation or not page.rect.contains(scope) or scope.is_empty:
        return []
    captions = list(_captions(page, scope))
    if not captions:
        return []
    dots, lines, guides = defaultdict(set), defaultdict(set), defaultdict(set)
    for path in page.get_drawings() if paths is None else paths:
        box = path["rect"]
        if not scope.contains(box):
            continue
        if _ink(path.get("color")):
            if (0.4 < box.width <= 4 and abs(box.width - box.height) <= .1 * box.width
                    and len(path["items"]) >= 4 and all(item[0] == "c" for item in path["items"])):
                dots[round((box.y0 + box.y1) / 2, 2)].add(
                    (round((box.x0 + box.x1) / 2, 2), round(box.width / 2, 2))
                )
            elif len(path["items"]) == 1 and path["items"][0][0] == "l":
                if box.height < .03 and box.width >= .4:
                    lines[round(box.y0, 2)].add((box.x0, box.x1))
                if box.width < .03 and box.height >= .4:
                    guides[round(box.x0, 2)].add((box.y0, box.y1))
    def has_guide(x, y, r):
        return any(abs(x - gx) <= .05 and abs(y - r - end) <= .10
                   for gx in (round(x + d, 2) for d in (-.02, -.01, 0, .01, .02))
                   for _, end in guides.get(gx, ()))
    possible = defaultdict(list)
    for y, row in dots.items():
        # A dimension segment lies between adjacent dots, not between endpoints
        # obtained by skipping a separate dimension in a chain.
        for (xa, ra), (xb, rb) in zip(sorted(row), sorted(row)[1:]):
            if xb - xa <= ra + rb or abs(ra - rb) > .10:
                continue
            if not (has_guide(xa, y, ra) and has_guide(xb, y, rb)):
                continue
            if not any(abs(a - xa - ra) <= .10 and abs(b - xb + rb) <= .10
                       for yy in (round(y + d, 2) for d in (-.01, 0, .01))
                       for a, b in lines.get(yy, ())):
                continue
            for i, (_, box) in enumerate(captions):
                centered = abs((box.x0 + box.x1 - xa - xb) / 2) <= max(ra, box.width / 3)
                left_note = -.35 * ra <= xa - ra - box.x1 <= 1.8 * ra
                if -.25 * box.height <= y - box.y1 <= .6 * box.height and (centered or left_note):
                    possible[(xa, xb, y)].append(i)
    uses = defaultdict(int)
    for matches in possible.values():
        for i in matches:
            uses[i] += 1
    return [HorizontalEvidence(captions[match[0]][0], *geometry)
            for geometry, match in sorted(possible.items(), key=lambda item: item[0][2])
            if len(match) == 1 and uses[match[0]] == 1]
