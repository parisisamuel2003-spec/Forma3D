"""Strict native reader for ruled, coded panel schedules with compact headers."""
import re
import fitz
from labelled_dimensions import normalized
from panel_table import NUMBER, UNIT

HEADER = ('cod', 'ref', 'descricao', 'comp', 'larg', 'alt', 'material', 'qnt')
MATERIALS = {'mdf', 'mdp', 'hdf', 'compensado'}
OTHER_UNIT = re.compile(r'(?:medidas em|dimensoes\s*\(?)\s*(?:cm|m|centimetros|metros)\b')


def inspect(page, text):
    norm = normalized(text)
    if 'listadepeca' not in re.sub(r'\s+', '', norm):
        return None
    if OTHER_UNIT.search(norm) or page.rotation:
        return None
    blocks = page.get_text('dict', flags=fitz.TEXTFLAGS_DICT | fitz.TEXT_INHIBIT_SPACES)['blocks']
    lines = []
    for block in blocks:
        for line in block.get('lines', ()):
            if line['dir'] != (1., 0.):
                continue
            label = ''.join(s['text'] for s in line['spans']).strip()
            if label:
                lines.append((fitz.Rect(line['bbox']), label))
    grid = page.find_tables()
    found = []
    for table in grid.tables:
        if not 5 <= table.row_count <= 50:
            continue
        def row(index):
            x, y, xx, yy = table.rows[index].bbox
            return sorted(((b, t) for b, t in lines
                           if x <= (b.x0+b.x1)/2 <= xx and y <= (b.y0+b.y1)/2 < yy),
                          key=lambda r:r[0].x0)
        title = ' '.join(normalized(t) for b,t in row(0))
        heads = row(1)
        if not re.match(r'lista de pecas?\b', title):
            continue
        if tuple(normalized(t).rstrip('.') for b,t in heads) != HEADER:
            continue
        centers = [(b.x0+b.x1)/2 for b,t in heads]
        boundaries = [table.bbox[0], *[(a+b)/2 for a,b in zip(centers,centers[1:])], table.bbox[2]]
        # Descriptions are sometimes left-aligned or wider than their header.
        # Require all eight cells in visible order and the seven narrow cells to
        # align with the corresponding header. Never concatenate separate cells.
        seen = set()
        result = []
        for i in range(2, table.row_count):
            cells = row(i)
            if len(cells) != 8:
                break
            if any(not boundaries[j] <= (b.x0+b.x1)/2 < boundaries[j+1]
                   for j,(b,t) in enumerate(cells) if j != 2):
                break
            _, values = zip(*cells)
            code, ref, name, length, width, thickness, material, qty = values
            if (code != str(i-1) or not re.fullmatch(r'\d{3,12}', ref) or ref in seen
                or not re.fullmatch(r'\d{1,2}', qty) or not 1 <= int(qty) <= 99
                or normalized(material) not in MATERIALS or not 2 <= len(name) <= 70
                or not all(NUMBER.fullmatch(n) for n in (length,width,thickness))):
                break
            dims = tuple(float(n.replace(',','.')) for n in (length,width,thickness))
            if not 25 <= min(dims[:2]) <= max(dims[:2]) <= 6000 or not 2 <= dims[2] <= 80 or min(dims[:2]) < 2*dims[2]:
                break
            seen.add(ref)
            box = fitz.Rect(cells[0][0])
            for b,_ in cells[1:]:
                box |= b
            focus = tuple(v/n for v,n in zip(box, (page.rect.width,page.rect.height)*2))
            result.append((code, name, dims, int(qty), material, focus))
        if len(result) == table.row_count-2:
            found.append(result)
    if len(found) == 1:
        return {'unit': 'mm' if UNIT.search(norm) else None, 'rows': found[0]}
    return None


def entries(report, confirmed_unit=None):
    if (report.get('unit') or confirmed_unit) != 'mm':
        return []
    answer=[]
    for code,name,dims,qty,material,focus in report['rows']:
        caption=' × '.join(f'{n:g}' for n in dims)
        model={'unit':'mm','overall_mm':list(dims),'pieces':[
            {'name':f'{code} - {name}', 'shape':'box','origin_mm':[0,0,0],'size_mm':list(dims)}],
            'questions':[],'warnings':[]}
        answer.append({'label':f'{code} - {name} ({caption} mm)',
            'focus':focus,'draft':{'kind':'partial','native_reference_volume':'chapa',
                                  'reference_section':int(code),'model':model},
            'status':'Dimensões da chapa lidas na lista de peças',
            'note':f'{caption} mm. Quantidade na lista: {qty}; material: {material}. '
                   'Exporta uma chapa para revisão, sem furação, recortes ou montagem.'})
    return answer

