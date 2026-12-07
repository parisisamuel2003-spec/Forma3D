"""Keep item evidence separate when a PDF visibly labels multiple products."""
import re

import caption_panel
from labelled_dimensions import extract, normalized

# Match headings, not sentences talking about an interior part. This is an
# intentionally small vocabulary; other layouts still use the standard route.
_TITLE = re.compile(
    r'^(?:\d{1,2}[.)–-]\s*)?(painel(?! (?:frontal|traseiro|lateral)\b)|'
    r'armario|gaveteiro|estante|balcao|bancada|mesa|roupeiro|gabinete)\b'
)
_NUMBER_OR_COTA = re.compile(r'\d|\b(?:altura|largura|profundidade|espessura|mdf)\b')


def items(page):
    """Read self-contained native PDF blocks without borrowing adjacent cotas."""
    if page.rotation:
        return []  # native text coordinates do not match a rotated thumbnail
    blocks = []
    for x0, y0, x1, y1, text, _, kind in page.get_text('blocks', sort=True):
        if kind != 0:
            continue
        rows = [row.strip() for row in text.splitlines() if row.strip()]
        headings = [i for i, row in enumerate(rows) if _TITLE.match(normalized(row))]
        if headings:
            blocks.append(((x0, y0, x1, y1), rows, headings))
    total = sum(len(headings) for _, _, headings in blocks)
    if total < 2:
        return []
    result = []
    page_rect = page.rect
    for index, (rect, rows, headings) in enumerate(blocks):
        x0, y0, x1, y1 = rect
        focus = [max(0., min(1., value)) for value in (
            x0/page_rect.width, y0/page_rect.height, x1/page_rect.width, y1/page_rect.height)]
        overlaps=any(
            index!=other_index and max(x0, other[0]) < min(x1, other[2]) and
            max(y0, other[1]) < min(y1, other[3])
            for other_index, (other, _, _) in enumerate(blocks))
        for i in headings:
            # If two item headings collapsed into one block or numerical
            # content predates the heading here, don't assign any shared cotas.
            read = None
            if (not overlaps and len(headings) == 1 and
                    not any(_NUMBER_OR_COTA.search(normalized(row)) for row in rows[:i])):
                chunk = '\n'.join(rows[i:])
                known, conflicts, _ = extract([chunk])
                read = caption_panel.preview(chunk, known, conflicts)
            result.append({'label': rows[i][:72], 'focus': focus,
                           'draft': read[0]['visual_draft'] if read else None})
    return result


def choose(items):
    return {'unit': 'mm', 'overall_mm': [], 'pieces': [], 'warnings': [],
            'questions': ['Selecione o móvel na lista.'],
            'pdf_caption_items': items}
