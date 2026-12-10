"""Check a printed dimension against a front edge of a selected raster shelf.

Only a visual association is returned. Pixels do not supply any dimensions,
units, placement coordinates in the model, or evidence of the rear edge.
"""
from dataclasses import dataclass
from io import BytesIO
import math

import fitz
from PIL import Image


@dataclass(frozen=True)
class EdgeMatch:
    printed: str
    image_bbox: tuple
    start_page_x: float
    stroke_page_ys: tuple


def _raster(page, row_scope):
    candidates = []
    for info in page.get_image_info(xrefs=True):
        a, b, c, d, _, _ = info["transform"]
        box = fitz.Rect(info["bbox"])
        if info["xref"] and a > 0 and d > 0 and abs(b)+abs(c) < .001 and box.contains(row_scope):
            candidates.append((info, box))
    if len(candidates) != 1:
        return None
    info, box = candidates[0]
    if info["width"]*info["height"] > 12_000_000:
        return None
    raw = page.parent.extract_image(info["xref"])
    if not raw:
        return None
    with Image.open(BytesIO(raw["image"])) as picture:
        return picture.convert("L"), box


def match_front(page, dimension, row_scope):
    """Look for two dark strokes with aligned starts in a selected shelf row."""
    if page.rotation or row_scope.is_empty or not page.rect.contains(row_scope):
        return None
    if not row_scope.x0 < dimension.left < dimension.right < row_scope.x1:
        return None
    located = _raster(page, row_scope)
    if located is None:
        return None
    im, box = located
    dx, dy = box.width/im.width, box.height/im.height
    if dx > .6 or dy > .6:
        return None
    left = (dimension.left-box.x0)/dx
    right = (dimension.right-box.x0)/dx
    y_min, y_max = (math.ceil((v-box.y0)/dy) for v in (row_scope.y0,row_scope.y1))
    if not 6 <= y_max-y_min <= 100 or right-left < 40:
        return None
    xs = range(max(round(left)-5, 3), min(round(left)+6, im.width-10))
    interior = range(round(left)+10, round(right)-6)
    if not interior or not 0 <= interior.start < interior.stop <= im.width:
        return None
    px = im.load()
    runs = []
    for y in range(y_min,min(y_max, im.height)):
        if (sum(px[x,y] <= 60 for x in interior)/len(interior) < .92):
            continue
        hits = [x for x in xs if min(px[x-i,y] for i in (1,2,3)) >= 87
                and max(px[x+i,y] for i in (0,1,2,3)) <= 65]
        if len(hits) != 1:
            continue
        if runs and y == runs[-1][-1][1]+1:
            runs[-1].append((hits[0],y))
        else:
            runs.append([(hits[0],y)])
    # Exclude solid dark bands and starts not shared by both shelf strokes.
    if len(runs) != 2 or any(len(r) > 8 for r in runs):
        return None
    if not 2 <= runs[1][0][1]-runs[0][-1][1] <= 25:
        return None
    starts = [x for run in runs for x,_ in run]
    if max(starts)-min(starts) > 3:
        return None
    return EdgeMatch(dimension.printed, tuple(box),
                     box.x0+dx*sum(starts)/len(starts),
                     tuple(box.y0+dy*sum(y for _,y in run)/len(run) for run in runs))
