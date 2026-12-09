"""Automatically propose unassigned cota readings for a named view group."""
import fitz

from native_named_sections import extract
from native_vertical_review import find_axes, read_axis


def discover(page):
    """Return aligned candidate labels only; not ownership or model dimensions."""
    groups = extract(page)
    if len(groups) != 1:
        return None
    group = groups[0]
    aa = next((s for s in group["sections"] if s["label"] == "AA"), None)
    if aa is None:
        return None
    rect = page.rect

    def title_box(caption):
        x0, y0, x1, y1 = caption["bounds"]
        return fitz.Rect(rect.x0+x0*rect.width, rect.y0+y0*rect.height,
                         rect.x0+x1*rect.width, rect.y0+y1*rect.height)

    front_box, aa_box = title_box(group["front"]), title_box(aa)
    if abs(front_box.y0-aa_box.y0) > max(front_box.height, aa_box.height):
        return None
    band = fitz.Rect(front_box.x1, rect.y0, aa_box.x0, min(front_box.y0, aa_box.y0))
    axes = find_axes(page, band)
    if len(axes) != 2:
        return None
    left, right = axes
    if right[0]-left[0] < 12 or any(abs(a-b) > .25 for a,b in zip(left[1:],right[1:])):
        return None
    marks = tuple(read_axis(page, axis, scope=band) for axis in axes)
    if any(mark is None for mark in marks):
        return None
    return {"page_index": group["page_index"], "code": group["code"],
            "candidate_marks": marks, "same_printed_label": marks[0].printed == marks[1].printed}
