"""Read an explicit slide-to-drawer-front note in an inverted raster banner.

Do not use the slide's setback as the drawer box's position in the cabinet.
"""
from collections import defaultdict
from itertools import groupby
from pathlib import Path
import io
import re
import unicodedata

import fitz
from PIL import Image, ImageOps

_NOTE = re.compile(
    r"\bfixar a corredi[cç]a na lateral,? com recuo de ([1-9]\d?)\s*mm"
    r" em rela[cç][aã]o [aà] frente da gaveta,? (?:para )?acionar a trava da corredi[cç]a\b"
)


def _value(s):
    s = " ".join(unicodedata.normalize("NFC", s).casefold().split())
    matches = list(_NOTE.finditer(s))
    return int(matches[0][1]) if len(matches) == 1 and not re.search(
        r"\b(?:aprox\w*|cerca|n[aã]o)\b", s) else None


def _bands(im):
    w, h = im.size
    rows = im.crop((int(.1 * w), 0, int(.9 * w), h)).resize((160, h)).tobytes()
    regions = []
    for solid, group in groupby(range(h), lambda y: sum(
            v < 150 for v in rows[y*160:(y+1)*160]) >= 100):
        line = list(group)
        if solid and len(line) >= 3:
            a, b = line[0], line[-1] + 1
            if regions and a - regions[-1][1] <= .011 * h:
                regions[-1][1] = b
            else:
                regions.append([a, b])
    return [(a, b) for a, b in regions if .013 * h <= b-a <= .035 * h]


def _scan(page, tessdata, zoom):
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), colorspace=fitz.csGRAY, alpha=False)
    im = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    w, h = im.size
    results = []
    for a, b in _bands(im)[:5]:
        bounds = (int(.055*w), a+int(.12*(b-a)), int(.945*w), b-int(.15*(b-a)))
        clip = ImageOps.invert(im.crop(bounds)).point(lambda p: 0 if p < 120 else 255)
        buf = io.BytesIO()
        ImageOps.expand(clip, border=35, fill=255).convert("RGB").save(buf, format="PNG")
        clip_pix = fitz.Pixmap(buf.getvalue())
        clip_pix.set_dpi(300, 300)
        with fitz.open("pdf", clip_pix.pdfocr_tobytes(language="por", tessdata=str(tessdata))) as ocr:
            if (n := _value(ocr[0].get_text())) is not None:
                results.append((n, (bounds[0]/w, bounds[1]/h, bounds[2]/w, bounds[3]/h)))
    return results


def entries(page, tessdata):
    evidence = review_page(page, tessdata)
    if evidence is None:
        return []
    n = evidence["slide_setback_from_drawer_front_mm"]
    return [{"label": "Corrediça da gaveta — recuo de instalação",
             "status": "Cota de ferragem • sem modelo 3D",
             "note": f"Pág. {evidence['page']}: recuo de {n} mm da corrediça em relação à frente da gaveta. "
                     "A medida não posiciona a gaveta no móvel. Para isso, importe um corte cotado "
                     "que mostre a distância entre a frente do móvel e a frente da caixa.",
             "focus": evidence["focus"], "draft": None, "diagnostic": True,
             "hardware_note": evidence}]


def review_page(page, tessdata):
    """Return evidence only when two embedded OCR renderings agree."""
    if not tessdata or not (Path(tessdata)/"por.traineddata").is_file() or page.rotation:
        return None
    if not 200 <= min(page.rect.width, page.rect.height) <= max(
            page.rect.width, page.rect.height) <= 850 or page.get_text().strip():
        return None
    images = page.get_image_info()
    if len(images) != 1 or (fitz.Rect(images[0]["bbox"]) & page.rect).get_area() < .95*page.rect.get_area():
        return None

    votes = defaultdict(list)
    try:
        for zoom in (4, 5):
            results = _scan(page, tessdata, zoom)
            if len(results) != 1:
                return None
            n, bounds = results[0]
            votes[n].append(bounds)
    except (RuntimeError, ValueError, OSError):
        return None
    if len(votes) != 1:
        return None
    n, (r, s) = next(iter(votes.items()))
    if any(abs(x-y) > .01 for x, y in zip(r, s)):
        return None
    return {"page": page.number + 1, "slide_setback_from_drawer_front_mm": n,
            "hardware": "corrediça", "focus": r, "box_setback_mm": None,
            "technical_export_allowed": False}
