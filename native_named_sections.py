"""Group explicitly named section captions within one PDF page for review only.

The same detail code can be reused on another sheet. This evidence does not
establish section plane, model dimensions, view bounds, or export readiness.
"""
from collections import defaultdict
import re

import fitz


_CAPTION = re.compile(
    r"(DET_[0-9]{1,4}-[A-Z])\s+[-–]\s+"
    r"(VISTA FRONTAL(?:\s+.*)?|CORTE\s+([A-Z])\s*[-–]?\s*\3)",
    re.IGNORECASE,
)


def extract(page):
    """Return distinct caption bounds normalized in displayed page coordinates."""
    rect = page.rect
    if rect.is_empty:
        return []
    matrix = page.rotation_matrix
    hits = defaultdict(lambda: defaultdict(list))
    for block in page.get_text(
        "dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
    )["blocks"]:
        for line in block.get("lines", ()):
            dx, dy = line["dir"]
            if dx * matrix.a + dy * matrix.c < .99 or abs(dx * matrix.b + dy * matrix.d) > .04:
                continue
            title = "".join(span["text"] for span in line["spans"]).strip()
            match = _CAPTION.fullmatch(title)
            if match is None:
                continue
            code, name, letter = match.groups()
            kind = letter.upper() * 2 if letter else "front"
            bounds = fitz.Rect(line["bbox"]) * matrix
            if bounds.is_empty or not rect.contains(bounds):
                continue
            bounds = tuple((v - origin) / size for v, origin, size in
                           zip(bounds, (rect.x0, rect.y0) * 2, (rect.width, rect.height) * 2))
            hits[code.upper()][kind].append({"caption": title, "bounds": bounds,
                                           "plain_front": name.upper() == "VISTA FRONTAL"})
    result = []
    for code, views in sorted(hits.items()):
        if "front" not in views or len(views) < 2 or any(len(v) != 1 for v in views.values()):
            continue
        front = views["front"][0]
        if not front["plain_front"]:
            continue
        sections = [{"label": kind, "caption": view[0]["caption"], "bounds": view[0]["bounds"]}
                    for kind, view in sorted(views.items()) if kind != "front"]
        result.append({"page_index": page.number, "code": code,
                       "front": {"caption": front["caption"], "bounds": front["bounds"]},
                       "sections": sections})
    return result
