"""Conservative fast preview for one MDF hook panel with a dimensioned caption."""
import re
import unicodedata

_NUMBER = r'[0-9]{1,5}(?:[,.][0-9]{1,3})?'
_UNIT = r'(?:mm|cm|m)(?![a-z])'
_FACT = rf'({_NUMBER})[ \t]*({_UNIT})?'
_SEP = r'\s*[x×]\s*'
_PAIR = rf'(?<![\w.,+-]){_FACT}{_SEP}{_FACT}'
_ANY_TUPLE = re.compile(rf'{_PAIR}(?:{_SEP}{_FACT})*')
_ORDER_LA = r'\s*\(\s*l\s*(?:[x×]\s*)?a\s*\)'
_MDF_THICKNESS = re.compile(
    rf'\bmdf\s*(?:com\s+espessura\s*:?\s*(?:de\s+)?|de\s+)?{_FACT}'
    rf'(?![\w.,]|{_SEP}[0-9])'
)
_MDF_POSTFIX_THICKNESS = re.compile(
    rf'\bmdf\b(?:[ \t]+[a-z]+)*(?:[ \t]+\([a-z][a-z .-]{{0,40}}\))?'
    rf'[ \t]+{_FACT}[ \t]+de[ \t]+espessura\b'
)
_EXPLICIT_THICKNESS = re.compile(rf'\bespessura(?:\s+(?:da chapa|do mdf))?\s*(?::|=|de\b)\s*{_FACT}(?![\w.,])')
_OTHER_GEOMETRY = re.compile(
    r'\b(?:outro\s+painel|paineis|prateleiras?|gaveteiros?|armarios?|estantes?|bancadas?|nichos?|'
    r'embalage(?:m|ns)|caixas?|mesas?|balcoes?|modulos?|curv\w*|oval|chanfr\w*|vazad\w*|recort\w*|trapez\w*|'
    r'circular(?:es)?|triangular(?:es)?|inclinad\w*|irregular\w*|alternativ\w*|aprox(?:\b|imad\w*))\b'
)
_FACTOR = {'m': 1000, 'cm': 10, 'mm': 1}
QUESTION = 'Envie uma vista frontal cotada com a posição dos ganchos e o detalhe cotado de um gancho.'


def _mm(number, unit):
    return round(float(number.replace(',', '.')) * _FACTOR[unit], 6)


def preview(text, known=None, conflicts=()):
    """Return (partial result, measured axes) or None; never a fabrication model."""
    s = text.split('\nPosições de cotas (0–1000):', 1)[0]
    s = ''.join(c for c in unicodedata.normalize('NFKD', s.casefold()) if not unicodedata.combining(c))
    if (len(re.findall(r'(?m)^[ \t]*(?:\d{1,2}(?:[.)–-][ \t]*|[ \t]+))?painel\b', s)) != 1
            or not re.search(r'\bganchos?\b', s)
            or not re.search(r'\bmdf\b', s) or _OTHER_GEOMETRY.search(s) or conflicts):
        return None
    # A single complete ordered tuple on the whole page is required. Do not
    # interpret extra tuple axes as thickness or merge cotas from two renders.
    tuples = list(_ANY_TUPLE.finditer(s))
    if len(tuples) != 1:
        return None
    group = tuples[0]
    pair = re.fullmatch(_PAIR, group[0])
    order = re.match(_ORDER_LA, s[group.end():])
    if not pair or not order:
        return None
    if re.match(r'\s*(?:/|ou\s+[0-9])', s[group.end()+order.end():]):
        return None
    w, wu, h, hu = pair.groups()
    if not hu:  # trailing shared unit is conventional; an absent last unit is not
        return None
    w, h = _mm(w, wu or hu), _mm(h, hu)
    thickness = {_mm(n, u) for n, u in _MDF_THICKNESS.findall(s) if u}
    thickness.update(_mm(n, u) for n, u in _MDF_POSTFIX_THICKNESS.findall(s) if u)
    for m in _EXPLICIT_THICKNESS.finditer(s):
        n, u = m.groups()
        if u and (thickness or m[0].startswith(('espessura da chapa', 'espessura do mdf'))):
            thickness.add(_mm(n, u))
    if len(thickness) != 1:
        return None
    t = thickness.pop()
    if not (1 <= t <= 100 and 2*t < min(w, h) <= max(w, h) <= 15000):
        return None
    axes = {'largura_mm': w, 'altura_mm': h, 'profundidade_mm': t}
    if any(k in axes and abs(axes[k] - v) > .01 for k, v in (known or {}).items()):
        return None
    body = {'unit': 'mm', 'overall_mm': [w, t, h], 'questions': [], 'warnings': [],
            'pieces': [{'name': 'Volume da chapa de MDF', 'shape': 'box',
                        'origin_mm': [0, 0, 0], 'size_mm': [w, t, h]}]}
    return {
        'unit': 'mm', 'overall_mm': [], 'pieces': [], 'questions': [QUESTION],
        'warnings': ['Volume da chapa pelas cotas da legenda; formato e furação ainda não conferidos. '
                     'Os ganchos não aparecem porque falta cotar a sua posição e geometria.'],
        'visual_draft': {'kind': 'partial', 'model': body, 'native_reference_volume': 'painel'},
        'caption_refinement': True,
    }, axes
