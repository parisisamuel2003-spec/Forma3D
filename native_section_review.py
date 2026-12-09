"""Select an isolated section on a titled grid, and read evidence for review.

This deliberately does not classify a stroke as a particular piece and
does not provide CAD geometry or measurements in physical units.
"""
import re

import fitz

from native_dimension_contours import attach
from native_dimension_lines import extract as dimensions
from native_view_pairs import extract as pairs, _normalize


_VIEW = re.compile(r"\b(?:vista (?:frontal|lateral|interna|externa)|corte transversal)\b")


def _titles(page):
    for block in page.get_text("dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in block.get("lines", ()):
            dx, dy = line["dir"]
            if dx < .99 or abs(dy) > .04:
                continue
            title = "".join(span["text"] for span in line["spans"]).strip()
            if len(title) <= 100 and _VIEW.search(_normalize(title)):
                yield fitz.Rect(line["bbox"])


def section_scope(page, section):
    """Return a conservative title-cell window, not an asserted view outline."""
    width, height = page.rect.width, page.rect.height
    title = fitz.Rect(tuple(a * b for a, b in zip(section["bounds"], (width, height) * 2)))
    if title.is_empty or not page.rect.contains(title):
        return None
    cx = (title.x0 + title.x1) / 2
    dy = title.height * 2.5
    rows = list(_titles(page))
    neighbors = sorted((a for a in rows if abs(a.y0 - title.y0) <= dy), key=lambda b: b.x0)
    matches = [i for i, a in enumerate(neighbors)
               if max(abs(u - v) for u, v in zip(a, title)) < .2]
    if len(matches) != 1 or not 0 < matches[0] < len(neighbors) - 1:
        return None
    i = matches[0]
    left, right = neighbors[i - 1], neighbors[i + 1]
    if left.x1 >= title.x0 or right.x0 <= title.x1:
        return None
    lx = ((left.x0 + left.x1) / 2 + cx) / 2
    rx = ((right.x0 + right.x1) / 2 + cx) / 2
    if not lx < title.x0 < title.x1 < rx:
        return None
    # Require a previous row to bound the cell vertically. A single caption
    # above the target may be an annotation, not a row at all.
    above = [a for a in rows if a.y1 < title.y0 - dy * 2]
    if not above:
        return None
    y = max(a.y0 for a in above)
    previous = [a for a in above if abs(a.y0 - y) <= dy]
    if len(previous) < 2:
        return None
    top = max(a.y1 for a in previous) + title.height
    bottom = min(left.y0, right.y0, title.y0) - title.height
    if bottom - top < 4 * title.height:
        return None
    return fitz.Rect(lx, top, rx, bottom)


def review(page):
    """Return figure code, cell and candidate readings; never an exportable model."""
    pairings = pairs(page)
    if not pairings or len(pairings) > 12:
        return []
    selected = [(p["code"], scope) for p in pairings if (scope := section_scope(page, p["section"]))]
    if not selected:
        return []
    paths = page.get_drawings()
    output = []
    for code, scope in selected:
        readings = attach(page, scope, dimensions(page, scope, paths=paths), paths=paths)
        if readings:
            output.append({"code": code, "scope": tuple(scope), "readings": readings})
    return output


def entries(page):
    """Build only non-exportable evidence cards for the existing PDF list."""
    result = []
    for item in review(page):
        lines = item["readings"]
        x0, y0, x1, y1 = item["scope"]
        focus = fitz.Rect(
            max(x0, min(line.dimension.left for line in lines) - 20),
            max(y0, min(line.dimension.ordinate for line in lines) - 14),
            min(x1, max(line.dimension.right for line in lines) + 20),
            min(y1, max(line.dimension.ordinate for line in lines) + 14),
        )
        bounds = tuple(a / b for a, b in zip(focus, (page.rect.width, page.rect.height) * 2))
        printed = " / ".join(line.dimension.printed for line in lines)
        result.append({
            "label": item["code"] + " • corte (cotas para revisão)",
            "focus": bounds,
            "draft": None,
            "diagnostic": True,
            "section_review_id": item["code"],
            "status": "Cotas do corte identificadas. Nenhum modelo disponível.",
            "note": f"Cotas horizontais impressas no corte: {printed}. Unidade e peças não confirmadas; nenhuma exportação foi liberada.",
        })
    return result
