"""Review tagged native-PDF cabinet views without inventing 3-D geometry."""
from decimal import Decimal
import re
import unicodedata

import fitz

_FRONT = "VISTA FRONTAL INTERNA"
_TOP = "VISTA SUPERIOR"
_SECTION = re.compile(r"CORTE ([A-Z]{1,3}|[0-9]{1,2})")
_TITLE = re.compile(r"([A-Z0-9][A-Z0-9-]{1,19})\s+[-–—]\s+(VISTA SUPERIOR|VISTA FRONTAL INTERNA|"
                    r"VISTA ABERTA|VISTA FECHADA|CORTE (?:[A-Z]{1,3}|[0-9]{1,2}))")
_COUNT_LABELS = {"GAVETA": "gavetas", "SAPATEIRA": "sapateiras"}
_CAVA = re.compile(
    r"^(?:[0-9]{1,2}[-.)]\s*)?NAS? (GAVETAS?|PORTAS?) (?:DO|DOS|DA|DAS) ARMARIOS?,? "
    r"AS? CAVAS? (?:TERAO|TEM) ([0-9]{1,3}(?:[.,][0-9]{1,3})?)\s*(MM|CM|M) DE COMPRIMENTO(?:\b|$)"
)


def _norm(s):
    return " ".join("".join(c for c in unicodedata.normalize("NFD", s.upper())
                            if not unicodedata.combining(c)).split())


def _rows(page):
    """Return upright native text lines in the displayed page coordinates."""
    matrix = page.rotation_matrix
    origin = fitz.Point(0, 0) * matrix
    result = []
    for block in page.get_text("dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in block.get("lines", []):
            dx, dy = line["dir"]
            to = fitz.Point(dx, dy) * matrix
            if to.x - origin.x < .95 or abs(to.y - origin.y) > .12:
                continue
            s = _norm("".join(span["text"] for span in line["spans"]))
            if s:
                result.append((s, fitz.Rect(line["bbox"]) * matrix))
    return result


def _sheet(page):
    text = page.get_text()
    if not 0 < len(text) <= 10000 or not any(key in text.upper() for key in ("VISTA", "CORTE")):
        return None
    rows = _rows(page)
    if len(rows) > 500:
        return None
    titles = []
    for s, r in rows:
        if m := _TITLE.fullmatch(s):
            code, view = m.groups()
            if any(c.isdigit() for c in code) and any(c.isalpha() for c in code):
                titles.append((code, view, r))
    return (titles, rows) if 1 <= len(titles) <= 26 else None


def _count_front(page, caption, neighbors, labels):
    # Require peer captions on both sides at the same baseline and a
    # large native rectangle directly above the frontal title. Don’t
    # partition the drawing with fixed page offsets or count prose.
    y = caption.y0
    peers = [x for x in neighbors if abs(x.y0 - y) <= max(3, caption.height / 2)]
    before = [x.x1 for x in peers if x.x1 < caption.x0]
    after = [x.x0 for x in peers if x.x0 > caption.x1]
    if not before or not after:
        return None
    left, right = max(before), min(after)
    span = right - left
    if not 0 < span <= page.rect.width or len(labels) > 120:
        return None
    drawings = page.get_drawings()
    if len(drawings) > 3500:
        return None
    candidates = []
    for d in drawings:
        if len(d["items"]) != 1 or d["items"][0][0] != "re":
            continue
        box = d["rect"] * page.rotation_matrix
        if not (left < box.x0 < box.x1 < right and
                abs(box.x0 - caption.x0) <= .055 * span and box.x1 > caption.x1 and
                .43 * span <= box.width <= .90 * span and
                box.height >= .16 * page.rect.height and 0 < y - box.y1 <= .08 * page.rect.height):
            continue
        found = set()
        for s, loc in labels:
            if box.intersects(loc):
                if not box.contains(loc):
                    return None  # the frame cuts a label; it may belong to either view
                found.add((s, round((loc.x0 + loc.x1) / 2, 1), round((loc.y0 + loc.y1) / 2, 1)))
        candidates.append(found)
    if not candidates or any(frame != candidates[0] for frame in candidates[1:]):
        return None
    found = candidates[0]
    # A document can print the same text again at the same spot. If it
    # nearly coincides but isn't an exact duplicate, abstain on the count.
    for s, x, y in found:
        if any((t, u, v) != (s, x, y) and abs(u - x) < .7 and abs(v - y) < .7 for t, u, v in found):
            return None
    counts = {field: sum(t == label for t, _, _ in found) for label, field in _COUNT_LABELS.items()}
    return counts if 2 <= counts["gavetas"] <= 60 else None


def _cavas(chosen):
    buckets = {"gavetas": {}, "portas": {}}
    for p, _, rows in chosen:
        for label, _ in rows:
            if m := _CAVA.match(label):
                what, amount, unit = m.groups()
                n = Decimal(amount.replace(",", ".")) * {"M": 1000, "CM": 10, "MM": 1}[unit]
                if 0 < n <= 1500:
                    key = "gavetas" if what.startswith("GAVETA") else "portas"
                    buckets[key].setdefault(float(n), set()).add(p)
    return {k: {"comprimento_mm": next(iter(v)), "paginas": sorted(next(iter(v.values())))}
            if len(v) == 1 else {"conflito": True, "paginas": sorted(set().union(*v.values()))}
            for k, v in buckets.items() if v}


def entries(doc, page_number):
    """Return a diagnostic only; never produce pieces, positions or a model."""
    if doc.needs_pass or not 2 <= len(doc) <= 250 or not 0 <= page_number < len(doc):
        return []
    near = {}
    try:
        for idx in range(max(0, page_number - 1), min(len(doc), page_number + 2)):
            if sheet := _sheet(doc[idx]):
                near[idx + 1] = sheet
        if page_number + 1 not in near:
            return []
        ids = {i for i, _, _ in near[page_number + 1][0]}
        if len(ids) != 1:
            return []
        code = ids.pop()
        chosen = [(p, titles, rows) for p, (titles, rows) in near.items()
                  if {i for i, _, _ in titles} == {code}]
        fronts = [(p, titles, rows, r) for p, titles, rows in chosen
                  for _, view, r in titles if view == _FRONT]
        if len(fronts) != 1:
            return []
        front_page, titles, rows, rect = fronts[0]
        if not any(v == _TOP for _, v, _ in titles):
            return []
        sections = [(p, view) for p, titles, _ in chosen for _, view, _ in titles if _SECTION.fullmatch(view)]
        if not any(p != front_page for p, _ in sections):
            return []
        labels = [(s, r) for s, r in rows if s in _COUNT_LABELS]
        if not any(s == "GAVETA" for s, _ in labels):
            return []
        counts = _count_front(doc[front_page - 1], rect, [r for _, v, r in titles if v != _FRONT], labels)
        pulls = _cavas(chosen)
    except (ValueError, TypeError, OSError, RuntimeError, AttributeError, KeyError):
        return []
    details = {"codigo": code, "pagina_frontal": front_page,
               "paginas_relacionadas": [p for p, _, _ in chosen], "contagem_frontal": counts,
               "cortes": [{"pagina_pdf": p, "vista": view} for p, view in sections],
               "cavas": pulls, "technical_export_allowed": False}
    note = [f"Vistas com o código {code}. Contagem restrita à vista frontal interna da página {front_page} do PDF.",
            "Os cortes são outras vistas do móvel e não entram na contagem."]
    if counts:
        note.append(f"Rótulos na frontal interna: {counts['gavetas']} gavetas"
                    + (f" e {counts['sapateiras']} sapateiras." if counts["sapateiras"] else "."))
    else:
        note.append("Não consegui isolar o quadro da vista frontal com segurança. Confira a contagem nessa página.")
    for what, data in pulls.items():
        pv = ", ".join(map(str, data["paginas"]))
        if data.get("conflito"):
            note.append(f"Cavas de {what}: medidas divergentes nas páginas {pv}; confira as notas.")
        else:
            val = f'{data["comprimento_mm"]:g}'.replace(".", ",")
            note.append(f"Cavas de {what}: {val} mm de comprimento (notas do PDF, pág. {pv}). Não é medida da peça.")
    note.append("Confirme cotas e posições das peças internas antes de modelar. Nenhum SKP foi liberado.")
    return [{"label": f"{code} · vistas do mesmo móvel", "status": "Vistas vinculadas • somente conferência",
             "note": "\n".join(note), "draft": None, "focus": None, "diagnostic": True,
             "projection_unverified": True, "linked_views_review": details}]
