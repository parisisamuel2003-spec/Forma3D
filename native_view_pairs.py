"""Pair only explicitly coded orthographic captions on the same vector PDF page.

This is identification evidence, not geometry: the caption box is not the
extent of the view, and no numeric token in a caption is a dimension.
"""
from collections import defaultdict
import re
import unicodedata

import fitz

_CAPTION = re.compile(
    r"(?P<family>[a-z]{1,4}(?:\s*\.\s*[a-z]{1,4}){1,2})\s*\.?\s*"
    r"(?P<number>\d{1,4})\s*(?:[-–:]\s*)?"
    r"(?:marcenaria\s*[-–:]\s*)?"
    r"(?P<kind>vista frontal|corte transversal)(?:\s+"
    r"(?:do balcao|da bancada|do armario|do gaveteiro))?"
    r"(?:\s*[-–:]?\s*(?:vista\s+)?(?P<variant>\d{1,2}))?"
)


def _normalize(value):
    return "".join(
        c for c in unicodedata.normalize("NFKD", value.casefold())
        if not unicodedata.combining(c)
    )


def extract(page):
    """Return unique unnumbered front/cut pairs, with normalized caption bounds."""
    if page.rotation or page.rect.is_empty:
        return []
    seen = defaultdict(lambda: defaultdict(list))
    data = page.get_text("dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)
    for block in data["blocks"]:
        for line in block.get("lines", ()):
            dx, dy = line["dir"]
            if dx < 0.99 or abs(dy) > 0.04:
                continue
            title = "".join(span["text"] for span in line["spans"]).strip()
            match = _CAPTION.fullmatch(_normalize(title))
            if match is None:
                continue
            family = re.sub(r"\s+", "", match["family"]).upper()
            code = f"{family} {match['number']}"
            kind = "front" if match["kind"] == "vista frontal" else "section"
            box = fitz.Rect(line["bbox"]) & page.rect
            if box.is_empty:
                continue
            bounds = tuple(v / axis for v, axis in zip(box, (page.rect.width, page.rect.height) * 2))
            seen[code][kind].append((match["variant"], title, bounds))
    result = []
    for code, by_kind in sorted(seen.items()):
        if len(by_kind["front"]) != 1 or len(by_kind["section"]) != 1:
            continue
        front, section = by_kind["front"][0], by_kind["section"][0]
        # Even equal variant numbers do not prove the same section plane.
        if front[0] is not None or section[0] is not None:
            continue
        result.append({
            "code": code,
            "front": {"caption": front[1], "bounds": front[2]},
            "section": {"caption": section[1], "bounds": section[2]},
        })
    return result
