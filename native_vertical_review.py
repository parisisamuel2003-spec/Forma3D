"""Read outlined vertical dimension labels for review, not CAD.

The caller supplies a narrow band around an independently identified cota
column. The result does not identify the associated part or infer a unit.
"""
from dataclasses import dataclass
from io import BytesIO
import re
import subprocess

import fitz
from PIL import Image, ImageFilter, ImageOps


@dataclass(frozen=True)
class Evidence:
    printed: str
    axis_x: float
    top_y: float
    bottom_y: float


def _strokes(page, band, paths):
    matrix = page.rotation_matrix
    for path in page.get_drawings() if paths is None else paths:
        color = path.get("color")
        if (not color or max(color) > .15 or path.get("dashes") not in ("[] 0", None)
                or not 0 < (path.get("width") or 0) <= .7):
            continue
        for item in path["items"]:
            if item[0] != "l":
                continue
            a, b = item[1] * matrix, item[2] * matrix
            if (max(a.x, b.x) >= band.x0 - 15 and min(a.x,b.x) <= band.x1 + 15
                    and max(a.y,b.y) >= band.y0 - 4 and min(a.y,b.y) <= band.y1 + 4):
                yield a, b


def _has_end(ax, ay, strokes):
    cross, tick = False, False
    for a, b in strokes:
        dx, dy = abs(a.x-b.x), abs(a.y-b.y)
        if not min(a.x,b.x) + .2 < ax < max(a.x,b.x) - .2:
            continue
        if dy < .05 and abs(a.y-ay) <= .15 and dx >= 2:
            cross = True
        if (2 <= dx <= 12 and .55 <= dy/dx <= 1.6
                and abs((a.x+b.x)/2-ax) <= .35 and abs((a.y+b.y)/2-ay) <= .28):
            tick = True
    return cross and tick


def _ocr(page, region, zoom, psm):
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=region, colorspace=fitz.csGRAY)
    im = Image.frombytes("L", (pix.width, pix.height), pix.samples).rotate(-90, expand=True)
    im = ImageOps.expand(im, border=20, fill=255).point(lambda value: 0 if value < 105 else 255)
    data = BytesIO()
    im.filter(ImageFilter.MinFilter(3)).save(data, "PNG")
    try:
        proc = subprocess.run(["tesseract", "stdin", "stdout", "-l", "eng", "--psm", str(psm)],
                              input=data.getvalue(), capture_output=True, timeout=8, check=True)
        return proc.stdout.decode("utf-8").strip()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None


def find_axes(page, band, *, paths=None):
    """Find actual tick-ended, solid axes; these are not part dimensions."""
    if band.is_empty or not page.rect.contains(band):
        return ()
    strokes = list(_strokes(page, band, paths))
    axes = set()
    for a,b in strokes:
        if abs(a.x-b.x) > .05:
            continue
        x = (a.x+b.x)/2
        y0,y1 = sorted((a.y,b.y))
        if band.x0 <= x <= band.x1 and band.y0 <= y0 and y1 <= band.y1 and y1-y0 >= 90:
            if _has_end(x, y0, strokes) and _has_end(x, y1, strokes):
                axes.add(tuple(round(v, 2) for v in (x,y0,y1)))
    return tuple(sorted(axes))


def read_axis(page, axis, *, scope=None):
    """OCR a prequalified axis. This gives text for review only."""
    x, y0, y1 = axis
    center = (y0+y1)/2
    half = min(24, (y1-y0)*.10)
    region = fitz.Rect(x-10, center-half, x-1, center+half)
    if not page.rect.contains(region) or (scope is not None and not scope.contains(region)):
        return None
    labels = [_ocr(page, region, zoom, psm) for zoom,psm in ((5,7),(7,7),(7,8))]
    label = labels[0]
    if label and re.fullmatch(r"[1-9]\d{0,3}(?:[,\.]\d{1,3})?", label) and all(s == label for s in labels):
        return Evidence(label, x, y0, y1)
    return None



def read(page, band, *, paths=None):
    """Require one solid line with two tick/cross ends and concordant OCR."""
    if band.width > 14:
        return None
    axes = find_axes(page, band, paths=paths)
    return read_axis(page, axes[0]) if len(axes) == 1 else None
