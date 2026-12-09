"""Keep item evidence separate when a PDF visibly labels multiple products."""
import re

from fitz import TEXT_PRESERVE_LIGATURES, TEXT_PRESERVE_WHITESPACE

import caption_panel
import caption_drawer
import caption_modules
import drawer_view_links
from labelled_dimensions import extract, normalized

# Match headings, not sentences talking about an interior part. This is an
# intentionally small vocabulary; other layouts still use the standard route.
_TITLE = re.compile(
    r'^(?:\d{1,2}(?:[.)–-][ \t]*|[ \t]+))?(painel(?! (?:frontal|traseiro|lateral)\b)|'
    r'armario|gaveteiro|estantes?|balcao|bancada|mesa|roupeiro|gabinete|suporte (?:de|para) monitor)\b'
)
_NUMBER_OR_COTA = re.compile(r'\d|\b(?:altura|largura|profundidade|espessura|mdf)\b')


def _bands(page):
    # MuPDF may put two columns in the same native block when content-stream
    # insertion order changes. Split only x-disjoint horizontal line bands.
    for block in page.get_text('dict', flags=TEXT_PRESERVE_LIGATURES | TEXT_PRESERVE_WHITESPACE)['blocks']:
        if block['type'] != 0:
            continue
        lines=[]
        for line in block['lines']:
            if line['dir'] != (1., 0.):
                continue
            row=''.join(span['text'] for span in line['spans']).strip()
            if row: lines.append((line['bbox'],row))
        bands=[]
        for rect,row in sorted(lines,key=lambda line:line[0][0]):
            if not bands or rect[0]>bands[-1][0]+8:
                bands.append((rect[2],[(rect,row)]))
            else:
                right,members=bands[-1]
                members.append((rect,row))
                bands[-1]=(max(right,rect[2]),members)
        for _,members in bands:
            points=[r for r,_ in members]
            rows=[line for _,line in sorted(members,key=lambda x:(x[0][1],x[0][0]))]
            yield (min(r[0] for r in points),min(r[1] for r in points),
                   max(r[2] for r in points),max(r[3] for r in points)),rows


def inspect(page):
    """Return (catalog items, single caption result) from isolated native blocks."""
    if page.rotation:
        return [], None  # native text coordinates do not match a rotated thumbnail
    blocks = []
    for rect, rows in _bands(page):
        headings = [i for i, row in enumerate(rows) if _TITLE.match(normalized(row))]
        if headings:
            blocks.append((rect, rows, headings))
    blocks.sort(key=lambda block:(block[0][1],block[0][0]))
    total = sum(len(headings) for _, _, headings in blocks)
    if not total:
        return [], None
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
                read = caption_panel.preview(chunk, known, conflicts) or caption_drawer.preview(chunk, known, conflicts)
                if not read:
                    sections=caption_modules.inspect(chunk, known, conflicts, focus)
                    if sections:
                        if len(sections)>1:
                            for section in sections:
                                section['caption_group']=(index,i)
                        result.extend(sections)
                        continue
            auto = drawer_view_links.combine_pdf_pages(read,page) if read else None
            if total == 1 and not auto:
                return [], read
            detail = read[0].get('caption_detail', {}) if read else {}
            linked=None
            if read and (tag:=read[0].get('caption_link')):
                # A repeated tag would let a chosen item borrow another item's
                # measurements. Accept only IDs unique across the principal PDF.
                doc=page.parent
                if auto or (doc and len(doc)<=60 and sum(
                    drawer_view_links.identifiers(p.get_text()).count(tag['id']) for p in doc
                )==1):
                    linked=read
            result.append({'label': detail.get('label', rows[i][:72]), 'focus': focus,
                           'draft': read[0]['visual_draft'] if read else None,
                           'status': detail.get('status'), 'note': detail.get('note'),
                           'linked_caption':linked, 'auto_details':auto})
    return result, None


def choose(items):
    return {'unit': 'mm', 'overall_mm': [], 'pieces': [], 'warnings': [],
            'questions': ['Selecione o móvel na lista.'],
            'pdf_caption_items': items}
