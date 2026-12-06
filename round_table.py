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
    w,h,t,p,b,s=(next(iter(results[k])) for k in LABELS)
    if not (1<=p<=b<=w<=15000 and 1<=s and 1<=t and 1<=h-s-t and h<=15000):
        return None
    def part(name,d,z,z_size):
        return {'name':name,'shape':'cylinder','origin_mm':[(w-d)/2,(w-d)/2,z],
                'size_mm':[d,d,z_size]}
    pieces=[part('Base circular',b,0,s),part('Pedestal central',p,s,h-s-t),part('Tampo circular',w,h-t,t)]
    warnings=[f'Cotas lidas no desenho. Altura do pedestal calculada: {h:g} − {s:g} − {t:g} = {h-s-t:g} mm.',
              'Curvas representadas por faces. Prévia de três peças; não valida estabilidade ou fixações.']
    model={'unit':'mm','overall_mm':[w,w,h],'pieces':pieces,'questions':[],'warnings':warnings}
    parse_geometry(model)
    return {**model,'visual_draft':{'kind':'measured_parts','model':model}}
