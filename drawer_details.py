"""Reconstruct explicitly indexed, dimensioned fronts and dividers across two views."""
from itertools import combinations
import re

from labelled_dimensions import normalized

_SECTION = re.compile(r'^(vista frontal|corte lateral)(?: cotad[oa])?\s*:?$')
_ORIGIN = re.compile(r'^origem:\s*canto inferior esquerdo frontal\.?$')
_ROW = re.compile(r'^(frente|divisoria)\s+([1-9][0-9]?)\s*:\s*(.*)$')
_FIELD = re.compile(r'(x|y|z|l|a|p)\s*[:=]\s*([0-9]{1,5}(?:[.,][0-9]{1,3})?)\s*(mm|cm|m)$')
_WANTED = {'vista frontal': set('xzla'), 'corte lateral': set('yp')}
_FACTOR = {'mm':1,'cm':10,'m':1000}
_KIND = {'frente':'Frente', 'divisoria':'Divisória'}
NEXT = 'Para concluir o móvel, faltam as cotas das caixas das gavetas, do corpo e das ferragens.'


def split_caption(text):
    """Keep the exterior and count scoped to the caption, never the view notes."""
    lines = text.splitlines()
    for i,line in enumerate(lines):
        if _SECTION.fullmatch(normalized(line.strip())) or _ORIGIN.fullmatch(normalized(line.strip())):
            return '\n'.join(lines[:i]), lines[i:]
    return text, []


def _fields(raw):
    fields = {}
    for token in raw.split(';'):
        if not token.strip():
            continue
        match = _FIELD.fullmatch(token.strip())
        if not match:
            return {}
        key,number,unit = match.groups()
        value = round(float(number.replace(',','.'))*_FACTOR[unit],6)
        if key in fields or value > 15000:
            return {}
        fields[key] = value
    return fields


def parts(lines, exterior, declared_count=None):
    """Reject ambiguous input. A complete pair of view rows is required per piece."""
    evidence = {section:{} for section in _WANTED}
    section = None
    seen = set()
    origin = False
    for line in lines:
        line = normalized(line.strip())
        if not line:
            continue
        if _ORIGIN.fullmatch(line) and section is None and not origin:
            origin=True
            continue
        if match:=_SECTION.fullmatch(line):
            section=match[1]
            if section in seen:
                return [], 'As vistas repetidas não permitem associar as mesmas peças com segurança.'
            seen.add(section)
            continue
        match = _ROW.fullmatch(line)
        if not (match and section):
            return [], 'As anotações não identificam cada peça e sua posição nas duas vistas.'
        kind,index,raw = match.groups()
        key = kind,int(index)
        values = _fields(raw)
        if key in evidence[section] or set(values)!=_WANTED[section]:
            return [], f'Cotas ausentes ou conflitantes em {_KIND[kind]} {index} ({section}).'
        evidence[section][key]=values
    if not origin:
        return [], 'Indique a origem das coordenadas nas vistas: canto inferior esquerdo frontal.'
    front,side=evidence.values()
    if not (front and side):
        return [], 'Faltam cotas na vista frontal ou no corte lateral do mesmo gaveteiro.'
    if front.keys()!=side.keys():
        missing = sorted(front.keys() ^ side.keys())
        kind,index=missing[0]
        where='corte lateral' if (kind,index) in front else 'vista frontal'
        return [], f'Faltam as cotas de {_KIND[kind]} {index} em {where}.'
    if len(front)>60 or (declared_count is not None and (
            sum(kind=='frente' for kind,i in front)>declared_count or
            any(i>declared_count for kind,i in front if kind=='frente'))):
        return [], 'A identificação das frentes não confere com a legenda.'
    shapes = []
    for kind,index in sorted(front,key=lambda x:(x[0]!='frente',x[1])):
        key=kind,index
        dims={**front[key],**side[key]}
        pos=[dims[c] for c in 'xyz']
        size=[dims[c] for c in 'lpa']
        if any(s<=0 or o+s>bound+1e-5 for o,s,bound in zip(pos,size,exterior)):
            return [], f'{_KIND[kind]} {index} tem cotas fora do volume externo.'
        shapes.append({'name':f'{_KIND[kind]} {index}', 'shape':'box', 'origin_mm':pos, 'size_mm':size})
    for a,b in combinations(shapes,2):
        a0,a1=a['origin_mm'],[p+s for p,s in zip(a['origin_mm'],a['size_mm'])]
        b0,b1=b['origin_mm'],[p+s for p,s in zip(b['origin_mm'],b['size_mm'])]
        if all(min(x,y)-max(u,v)>1e-5 for x,y,u,v in zip(a1,b1,a0,b0)):
            return [], f"{a['name']} e {b['name']} se sobrepõem nas posições cotadas."
    return shapes, None


def model(shapes):
    # The CAD engine expects the tight bounds of the supplied parts, not the
    # envelope of the cabinet; original coordinates remain in the evidence.
    low=[min(p['origin_mm'][i] for p in shapes) for i in range(3)]
    high=[max(p['origin_mm'][i]+p['size_mm'][i] for p in shapes) for i in range(3)]
    return {'unit':'mm','overall_mm':[hi-lo for lo,hi in zip(low,high)],
            'questions':[],'warnings':[],'pieces':shapes}
