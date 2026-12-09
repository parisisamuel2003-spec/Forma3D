"""Cross-check external dimensions using a numbered plan-view marker.

This result is an envelope for review, not a fabrication model.
"""
from collections import defaultdict
from decimal import Decimal
import re

import fitz

from native_text_height_contours import read


_PLAN = re.compile(r"DETALHE\s+(\d+)\s*:\s*PLANTA BAIXA")
_VIEW = re.compile(r"DETALHE\s+(\d+)\s*:\s*VISTA\s+(\d+)")
_UNITS = re.compile(r"COTAS EM (METROS|CENT[IÍ]METROS|MIL[IÍ]METROS|M|CM|MM)")


def _text(page):
    for block in page.get_text(
        "dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
    )["blocks"]:
        for line in block.get("lines", ()):
            dx, dy = line["dir"]
            if dx > .99 and abs(dy) < .04:
                yield "".join(s["text"] for s in line["spans"]).strip().upper(), fitz.Rect(line["bbox"])


def _follows(caption, outline):
    return (0 < caption.y0-outline.y1 <= 22
            and min(caption.x1,outline.x1)-max(caption.x0,outline.x0)
            >= min(caption.width,outline.width)*.55)


def _faces_plan(path, outline, label):
    r = path["rect"]
    if (path.get("color") != (0.,0.,0.) or path.get("dashes") != "[] 0"
            or not 5 <= r.width <= 25 or not 8 <= r.height <= 35):
        return False
    items = path["items"]
    if len(items) != 3 or any(s[0] != "l" for s in items):
        return False
    vertices = [(round(i[1].x,2),round(i[1].y,2)) for i in items]
    ends = [(round(i[2].x,2),round(i[2].y,2)) for i in items]
    if len(set(vertices)) != 3 or any(ends[i] != vertices[(i+1)%3] for i in range(3)):
        return False
    pts = sorted(vertices)
    if r.x0 > outline.x1:
        tip, ends = pts[0], pts[1:]
        gap = r.x0-outline.x1
    elif r.x1 < outline.x0:
        tip, ends = pts[-1], pts[:2]
        gap = outline.x0-r.x1
    else:
        return False
    if (not 6 < gap < 85 or abs(ends[0][0]-ends[1][0]) > .15
            or abs(tip[1]-(ends[0][1]+ends[1][1])/2) > .4
            or abs(tip[1]-(outline.y0+outline.y1)/2) > outline.height*.18):
        return False
    # Verify the numeral's center is inside the three drawn sides.
    if not r.contains(label):
        return False
    center = ((label.x0+label.x1)/2, (label.y0+label.y1)/2)
    signs = [(b[0]-a[0])*(center[1]-a[1])-(b[1]-a[1])*(center[0]-a[0])
             for a,b in zip(vertices,vertices[1:]+vertices[:1])]
    return min(signs) > 0 or max(signs) < 0


def read_envelope(page):
    if page.rotation:
        return []
    lines = list(_text(page))
    units = {m[1] for text,_ in lines if (m := _UNITS.fullmatch(text))}
    # This route intentionally accepts the explicit sheet note only.
    if units != {"METROS"}:
        return []
    plans, views = defaultdict(list), defaultdict(list)
    for text, box in lines:
        if m := _PLAN.fullmatch(text):
            plans[m[1]].append(box)
        if m := _VIEW.fullmatch(text):
            views[m[1]].append((m[2],box))
    records = [code for code in plans if len(plans[code]) == len(views[code]) == 1]
    if not records:
        return []
    ys, xs = read(page,page.rect), read(page,page.rect,horizontal=True)
    paths = page.get_drawings()
    out = []
    for code in records:
        number, caption = views[code][0]
        widths = [m for m in ys if _follows(plans[code][0],fitz.Rect(m["contour"]))]
        heights = [m for m in ys if _follows(caption,fitz.Rect(m["contour"]))]
        if len(widths) != 1 or len(heights) != 1:
            continue
        w, h = widths[0], heights[0]
        contour = fitz.Rect(w["contour"])
        depths = [m for m in xs if m["contour"] == w["contour"]]
        if len(depths) != 1 or contour.intersects(fitz.Rect(h["contour"])):
            continue
        marker_count = sum(_faces_plan(path,contour,box) for text, box in lines
                           if text == number for path in paths)
        if marker_count != 1:
            continue
        labels = (w["printed"],depths[0]["printed"],h["printed"])
        measures = [Decimal(v.replace(",","."))*1000 for v in labels]
        if any(not 0 < x <= 10000 or x != int(x) for x in measures):
            continue
        out.append({"kind": "envelope_review", "detail": code, "view": number,
                    "size_mm": tuple(int(x) for x in measures), "printed": labels,
                    "plan_contour": w["contour"], "view_contour": h["contour"]})
    return out if len(out) == 1 else []


def entries(page):
    """Adapt verified dimensions to the existing nontechnical preview/export."""
    items = []
    for report in read_envelope(page):
        size = list(report["size_mm"])
        w, d, h = size
        label = f"Detalhe {report['detail']} - volume de referência"
        width, height = page.rect.width, page.rect.height
        focus = [v/axis for v,axis in zip(report["view_contour"], (width,height)*2)]
        items.append({"label": label, "focus": focus,
                      "status": "Volume externo conferido na planta e na vista",
                      "note": f"Cotas gerais: {w} × {d} × {h} mm (L × P × A). "
                              "Só o volume externo, sem peças internas ou ferragens. Não serve para fabricação.",
                      "draft": {"kind": "partial", "native_reference_volume": "volume",
                                "model": {"unit": "mm", "overall_mm": size, "questions": [], "warnings": [],
                                          "pieces": [{"name": label, "shape": "box", "origin_mm": [0,0,0],
                                                      "size_mm": size}]}}})
        from native_linked_shelf_review import read_linked
        shelves = read_linked(page,report)
        for index,shelf in enumerate(shelves,1):
            focus = [v/axis for v,axis in zip(shelf["section_trace"], (width,height)*2)]
            cut = shelf["cut_views"][0].split()[-1].upper()
            items.append({"label": f"Detalhe {report['detail']} - prateleira {index} (corte {cut})",
                          "focus": focus,
                          "status": "Profundidade e espessura confirmadas no corte",
                          "note": f"{shelf['depth_mm']:g} mm de profundidade e "
                                  f"{shelf['thickness_mm']:g} mm de espessura. "
                                  "Informe a largura da peça para salvar uma chapa avulsa de revisão. "
                                  "Posição de montagem não confirmada.",
                          "shelf": shelf, "cabinet_extents": (d,w,h), "draft": None})
    return items
