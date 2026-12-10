"""Scoped native-text reader for a documented drawer installation pattern.

It only proposes evidence for review. It cannot identify a drawer's opening,
read its cut list, or export furniture by itself.
"""
import re

from shelf_chain_assembly_review import inches

_QUOTE = r'(?:\d{1,3}(?:\s+\d{1,2}/\d{1,2})?|\d{1,2}/\d{1,2})"'
_CAP = '(' + _QUOTE + ')'
_TITLE = re.compile(r"(?im)^\s*(?:\d{1,2}\s*[.\-–—]?\s*)?install drawer boxes\s*$")
_OTHER_STEP = re.compile(r"(?im)^\s*\d{1,2}\s*[.\-–—]?\s*[a-z][^\n]{5,80}$")
_CLAUSES = (
    (("relative_box_y", "box_y"), re.compile(
        r"\b(?:the\s+)?drawer boxes are set back " + _CAP +
        r" from the front of the front trim\s*\(" + _CAP +
        r" back from the front of the legs\)")),
    (("slide_gap",), re.compile(
        r"\b(?:slides|runners) that require " + _CAP + r" clearance on each side\b")),
    (("box_z", "box_headroom"), re.compile(
        r"\b(?:the\s+)?drawer boxes should be " + _CAP +
        r" up from the bottom of the drawer opening, leaving " + _CAP +
        r" clearance on the top\b")),
)


def _read_step(text):
    text = text.translate(str.maketrans({'“':'"', '”':'"', '″':'"', '\u00a0':' '}))
    headings = list(_TITLE.finditer(text))
    if len(headings) != 1:
        return None
    rest = text[headings[0].end():]
    next_step = _OTHER_STEP.search(rest)
    body = " ".join((rest[:next_step.start()] if next_step else rest).lower().split())
    if len(body) > 4000 or re.search(r"\b(?:about|approx\w*|roughly|not|instead|except)\b", body):
        return None
    values = {}
    evidence = []
    for keys, pattern in _CLAUSES:
        hits = list(pattern.finditer(body))
        if len(hits) != 1:
            return None
        hit = hits[0]
        for key, token in zip(keys, hit.groups()):
            values[key] = " ".join(token.split())
        evidence.append({"fields": keys, "normalized_snippet": hit[0]})
    try:
        t, b = map(inches, (values["relative_box_y"], values["box_y"]))
        for token in values.values():
            inches(token)
    except ValueError:
        return None
    if b <= t:
        return None
    return values, evidence


def read_pdf(path):
    """Return a unique 1-based source page, or None for absent/ambiguous data."""
    import fitz
    candidates = []
    with fitz.open(path) as doc:
        for index, page in enumerate(doc, start=1):
            text = page.get_text()
            if _TITLE.search(text):
                candidates.append((index, _read_step(text)))
    if len(candidates) != 1 or candidates[0][1] is None:
        return None
    page, (values, evidence) = candidates[0]
    return {"source_page": page, "values": values, "evidence": evidence,
            "technical_export_allowed": False}
