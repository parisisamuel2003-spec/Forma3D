"""Pair native, cotated drawer views only when they declare the same item ID."""
from copy import deepcopy
import re

import drawer_details as detail
from labelled_dimensions import normalized

_ID = re.compile(r'^\s*referencia do movel\s*:\s*([a-z0-9][a-z0-9-]{3,31})\s*$')


def identifiers(text):
    return [m[1] for row in normalized(text).splitlines() if (m:=_ID.fullmatch(row))]


def reference(text):
    tagged = identifiers(text)
    if len(tagged)==1 and re.search('[a-z]',tagged[0]) and re.search('[0-9]',tagged[0]):
        return tagged[0]
    return None


def _sections(lines):
    """Read sections of one source with its own independently declared origin."""
    found = {}
    current = None
    origin = False
    for line in lines:
        row = normalized(line).strip()
        if not row:
            continue
        if detail._ORIGIN.fullmatch(row) and not origin and current is None:
            origin = True
            continue
        if m:=detail._SECTION.fullmatch(row):
            current = m[1]
            if not origin or current in found:
                return None
            found[current] = []
            continue
        if not (origin and current and detail._ROW.fullmatch(row)):
            return None
        found[current].append(row)
    return found if origin and found and all(found.values()) else None


def combine(ready, documents, *, keep_single=False):
    """Keep the confirmed draft if an added file is mismatched or incomplete."""
    from caption_drawer import preview
    prior,axes = ready
    tag = prior['caption_link']
    caption,existing = detail.split_caption(tag['source'])

    def reject(message):
        result = deepcopy(prior)
        result['questions'] = [message]
        result['caption_detail']['note'] += ' ' + message
        result['caption_detail']['status'] = 'Prévia preservada. As vistas extras não foram combinadas.'
        return result,axes

    merged = _sections(existing) if existing else {}
    if merged is None:
        return reject('A identificação ou a origem das vistas no PDF principal não confere.')
    for incoming in documents:
        if not incoming or reference(incoming)!=tag['id']:
            return reject('Use PDFs cotados com a mesma referência do móvel que aparece no PDF principal.')
        lines = [row for row in incoming.splitlines() if not _ID.fullmatch(normalized(row))]
        sections = _sections(lines)
        if not sections:
            return reject('Cada PDF de detalhe precisa indicar a origem frontal e identificar a vista e as peças.')
        for section,rows in sections.items():
            if section in merged and sorted(merged[section])!=sorted(rows):
                return reject('As cotas da mesma vista aparecem em versões diferentes. Remova a versão que não vale.')
            merged[section] = rows
    if set(merged)!={'vista frontal','corte lateral'}:
        missing = 'corte lateral' if 'vista frontal' in merged else 'vista frontal'
        result, axes = reject(f'Falta o PDF de {missing} cotado com a mesma referência do móvel.')
        if keep_single and len(merged)==1:
            result['caption_pending_view_pair']=True
        return result, axes
    blocks = [caption,'Origem: canto inferior esquerdo frontal']
    for section,rows in merged.items():
        blocks.extend([section,*rows])
    result = preview('\n'.join(blocks), axes)
    if not result or not result[0]['visual_draft']['model']['pieces']:
        return reject('As cotas das vistas extras não conferem com o volume externo.')
    if not result[0].get('caption_verified_views'):
        return reject(result[0]['questions'][0])
    return result

def combine_pdf_pages(ready, page):
    """Read supplementary native pages only when every same-ID page is a detail."""
    prior,axes=ready
    tag=prior.get('caption_link')
    doc=page.parent
    if not tag or prior.get('caption_verified_views') or not doc or not 2<=len(doc)<=16:
        return None
    item=tag['id']
    if identifiers(page.get_text()).count(item)!=1:
        return None
    docs=[]
    for i in range(len(doc)):
        if i==page.number:
            continue
        view=doc[i]
        source=view.get_text()
        if item not in identifiers(source):
            continue
        # No caption, unrelated annotations, multiple IDs or rotated coordinate frame.
        if view.rotation or len(source)>3000 or reference(source)!=item:
            return None
        lines=[row for row in source.splitlines() if not _ID.fullmatch(normalized(row))]
        if not _sections(lines):
            return None
        docs.append(source)
    if not docs:
        return None
    result,_=combine(ready,docs)
    if result.get('caption_verified_views') and result['questions']==[detail.NEXT]:
        return result
    return None
