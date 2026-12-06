"""Conservative local builder for a labelled three-piece circular pedestal table."""
import re
from engine import parse_geometry
from labelled_dimensions import normalized, VALUE

TITLE = re.compile(r'^mesa (?:redonda|circular) (?:com |de )?pedestal central\.?$')
COMPLEX = re.compile(r'\b(?:pes|sapatas|extensivel|dobravel|oval|conic[ao]s?|chanfrad[ao]s?)\b')
# OCR may render the accented â as d. Only the explicit label tolerates that error.
LABELS = {
    'top_d': r'di[ad]metro (?:do )?tampo',
    'height': r'altura total',
    'top_t': r'espessura (?:do )?tampo',
    'post_d': r'di[ad]metro (?:do )?pedestal',
    'base_d': r'di[ad]metro (?:da )?base',
    'base_t': r'espessura (?:da )?base',
}
PATTERNS = {k: re.compile(rf'^{label}\s*[:=–-]\s*({VALUE})\.?$') for k,label in LABELS.items()}

MANUAL_FIELDS = {
    'top_d': 'Diâmetro do tampo', 'height': 'Altura total',
    'top_t': 'Espessura do tampo', 'post_d': 'Diâmetro do pedestal',
    'base_d': 'Diâmetro da base', 'base_t': 'Espessura da base',
}

def manual_round_table(texts):
    values={}
    for key,label in MANUAL_FIELDS.items():
        raw=str(texts.get(key,'')).strip().lower()
        m=re.fullmatch(r'([0-9]+(?:[.,][0-9]+)?)\s*(mm|cm|m)?',raw)
        if not m:
            raise ValueError(f'{label}: informe uma medida, por exemplo 700 mm ou 70 cm.')
        value=float(m[1].replace(',','.'))*{None:1,'mm':1,'cm':10,'m':1000}[m[2]]
        if not 1<=value<=15000:
            raise ValueError(f'{label}: informe entre 1 e 15.000 mm.')
        values[key]=round(value,6)
    return build_round_pedestal(values, source='Cotas informadas')

def round_pedestal(texts):
    """Unknown, conflicting or non-cylindrical dimensions never enter this shortcut."""
    sources = [normalized(s[:5000]) for s in texts]
    lines = [line.strip().lstrip(' •*-') for s in sources for line in s.splitlines()]
    if not any(TITLE.fullmatch(line) for line in lines) or any(COMPLEX.search(line) for line in lines):
        return None
    results={k:set() for k in LABELS}
    for line in lines:
        for k,pattern in PATTERNS.items():
            match=pattern.fullmatch(line)
            if not match: continue
            amount,unit=re.fullmatch(r'([0-9]+(?:[.,][0-9]+)?)\s*(mm|cm|m)',match[1]).groups()
            results[k].add(round(float(amount.replace(',','.'))*{'mm':1,'cm':10,'m':1000}[unit],6))
    if any(len(pool)!=1 for pool in results.values()): return None
    try:
        return build_round_pedestal({k:next(iter(pool)) for k,pool in results.items()}, source='Cotas lidas no desenho')
    except ValueError:
        return None

def build_round_pedestal(values, *, source):
    w,h,t,p,b,s=(values[k] for k in LABELS)
    if not (1<=p<=b<=w<=15000):
        raise ValueError('O pedestal não pode ser mais largo que a base, nem a base mais larga que o tampo.')
    if not (1<=s and 1<=t and 1<=h-s-t and h<=15000):
        raise ValueError('A altura total precisa acomodar o tampo, a base e o pedestal.')
    def part(name,d,z,z_size):
        return {'name':name,'shape':'cylinder','origin_mm':[(w-d)/2,(w-d)/2,z],
                'size_mm':[d,d,z_size]}
    pieces=[part('Base circular',b,0,s),part('Pedestal central',p,s,h-s-t),part('Tampo circular',w,h-t,t)]
    warnings=[f'{source}. Altura do pedestal calculada: {h:g} − {s:g} − {t:g} = {h-s-t:g} mm.',
              'Curvas representadas por faces. Prévia de três peças; não valida estabilidade ou fixações.']
    model={'unit':'mm','overall_mm':[w,w,h],'pieces':pieces,'questions':[],'warnings':warnings}
    parse_geometry(model)
    return {**model,'visual_draft':{'kind':'measured_parts','model':model}}
