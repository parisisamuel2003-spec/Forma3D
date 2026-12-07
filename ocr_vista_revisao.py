"""Pilot only: localize image evidence for review without returning any CAD value."""

from dataclasses import dataclass

from PIL import Image, ImageFilter, ImageOps

from ocr_vertical_localizado import mapped_tokens, Token


@dataclass(frozen=True)
class Vista:
    """A known view rectangle, in normalized coordinates of the original image.

    Caller must source views independently, e.g. user-marked rectangles. OCR
    numbers do not identify the object or establish the extent of a view.
    """
    ident: str
    box: tuple[float, float, float, float]


@dataclass(frozen=True)
class Revisao:
    vista: str
    eixo: str
    regiao: tuple[float, float, float, float]


def _agreement(image, ocr, clockwise):
    angle = Image.Transpose.ROTATE_270 if clockwise else Image.Transpose.ROTATE_90
    rotated = image.transpose(angle)
    sharpened = rotated.convert("L").filter(ImageFilter.UnsharpMask(
        radius=1.2, percent=115, threshold=2))
    first, second = (list(mapped_tokens(ocr(img, language="por+eng")))
                     for img in (rotated, sharpened))

    def near(a, b):
        return abs(a.x-b.x) < .012 and abs(a.y-b.y) < .018

    for a in first:
        same = [b for b in first if near(a, b)]
        repeat = [b for b in second if near(a, b)]
        if len(same) == len(repeat) == 1 and a.text == repeat[0].text:
            yield a if clockwise else Token(a.text, 1-a.x, 1-a.y)


def _links(image, token, views):
    gray = ImageOps.grayscale(image)
    gray.thumbnail((1300, 1300))
    w, h = gray.size
    if w < 450 or h < 300:
        return ()
    tx, ty = round(token.x*w), round(token.y*h)
    px = gray.load()

    def dark(x, y):
        return 0 <= x < w and 0 <= y < h and px[x, y] < 145

    hit = []
    for facing in (-1, 1):
        last = None
        for gap in range(max(2, round(.006*w)), round(.065*w)+1):
            x = tx + facing*gap
            if not dark(x, ty):
                continue
            lo = hi = ty
            while dark(x, lo-1):
                lo -= 1
            while dark(x, hi+1):
                hi += 1
            height = hi-lo
            if height < .12*h or not lo+.22*height <= ty <= hi-.22*height:
                continue
            owners = []
            for view in views:
                left, top, right, bottom = view.box
                edge = round(w*(left if facing == 1 else right))
                n = abs(edge-x)
                if ((edge-x)*facing < .018*w or n > .16*w
                        or abs(lo-top*h) > .015*h or abs(hi-bottom*h) > .015*h):
                    continue
                radius = max(2, round(.008*h))
                endpoint = max(2, round(.006*w))

                def joins(y):
                    for yy in range(y-radius, y+radius+1):
                        # Require ink near both ends and through most of the
                        # span, but allow a small conventional extension gap.
                        line = [dark(x+facing*i, yy) for i in range(1, n+1)]
                        if (any(line[:endpoint]) and any(line[-endpoint:])
                                and sum(line) >= .78*n):
                            return True
                    return False

                if joins(lo) and joins(hi):
                    owners.append(view.ident)
            if owners:
                signature = tuple(sorted(owners))
                # Collapse adjacent dark pixels belonging to the same stroke;
                # separate lines or competing sets of owners stay ambiguous.
                if last is None or gap-last[0] > 2 or signature != last[1]:
                    hit.append(signature)
                last = gap, signature
    return tuple(hit)


def localizar_altura(image, ocr, vistas):
    """Return only single, unambiguous review rectangles, never a numeric value."""
    views = tuple(vistas)
    if not views or len({v.ident for v in views}) != len(views):
        return ()
    for v in views:
        x0, y0, x1, y1 = v.box
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            return ()

    found = {v.ident: [] for v in views}
    for clockwise in (True, False):
        for token in _agreement(image, ocr, clockwise):
            owners = _links(image, token, views)
            if len(owners) == 1 and len(owners[0]) == 1:
                found[owners[0][0]].append(token)
            else:
                # Any visibly competing association invalidates that view.
                for ident in {ident for stroke in owners for ident in stroke}:
                    found[ident].extend((None, None))

    result = []
    for ident, tokens in found.items():
        if len(tokens) != 1:
            continue
        t = tokens[0]
        box = (max(0., t.x-.025), max(0., t.y-.09),
               min(1., t.x+.025), min(1., t.y+.09))
        result.append(Revisao(ident, "altura", box))
    return tuple(result)
