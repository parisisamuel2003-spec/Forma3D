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
    'post_h': r'altura (?:do )?pedestal',
}
PATTERNS = {k: re.compile(rf'^{label}\s*[:=–-]\s*({VALUE})\.?$') for k,label in LABELS.items()}

MANUAL_FIELDS = {
    'top_d': 'Diâmetro do tampo', 'height': 'Altura total',
    'top_t': 'Espessura do tampo', 'post_d': 'Diâmetro do pedestal',
    'base_d': 'Diâmetro da base', 'base_t': 'Espessura da base',
}

def manual_round_table(texts, *, source='Cotas informadas'):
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
    return build_round_pedestal(values, source=source)

def inspect_round_pedestal(texts):
    """Read only confirmed geometry, retaining missing or conflicting dimensions."""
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
            value=round(float(amount.replace(',','.'))*{'mm':1,'cm':10,'m':1000}[unit],6)
            if 1<=value<=15000:
                results[k].add(value)
    values={k:next(iter(pool)) for k,pool in results.items() if len(pool)==1}
    conflicts=[k for k,pool in results.items() if len(pool)>1]
    derived=[]
    # Total height is the sum of the non-overlapping circular pieces.
    if 'post_h' in values and not set(conflicts)&{'height','base_t','top_t'}:
        height_fields=('height','base_t','top_t')
        absent=[k for k in height_fields if k not in values]
        if len(absent)==1:
            key=absent[0]
            if key=='height': candidate=values['base_t']+values['post_h']+values['top_t']
            else: candidate=values['height']-values['post_h']-values['top_t' if key=='base_t' else 'base_t']
            if 1<=candidate<=15000:
                values[key]=round(candidate,6)
                derived.append(key)
        elif not absent and abs(values['height']-values['base_t']-values['post_h']-values['top_t'])>.5:
            conflicts.append('height')
    # Keep the solid model from filling a contradictory or implausible cota.
    for key in conflicts: values.pop(key,None)
    pending=[k for k in MANUAL_FIELDS if k not in values]
    return {'values':{k:v for k,v in values.items() if k in MANUAL_FIELDS},
            'pending':pending,'conflicts':conflicts,'derived':derived}

def round_pedestal(texts):
    """Build only when the complete recognised reference is internally consistent."""
    form=inspect_round_pedestal(texts)
    if not form or form['pending']: return None
    try:
        return build_round_pedestal(form['values'],source='Cotas lidas no desenho',derived=form['derived'])
    except ValueError:
        return None

def round_from_reference(texts):
    """Either return a complete model or a targeted form, without loading Qwen."""
    form=inspect_round_pedestal(texts)
    if form is None: return None
    if not form['pending']:
        try:
            return build_round_pedestal(form['values'],source='Cotas lidas no desenho',derived=form['derived'])
        except ValueError:
            # Diameter and vertical clearance constraints are reported explicitly.
            v=form['values']
            key='post_d' if v['post_d']>v['base_d'] else 'base_d' if v['base_d']>v['top_d'] else 'height'
            form['values'].pop(key)
            form['pending'].append(key)
            form['conflicts'].append(key)
    questions=[MANUAL_FIELDS[k]+(' • cotas incompatíveis' if k in form['conflicts'] else '') for k in form['pending']]
    return {'unit':'mm','overall_mm':[],'pieces':[],'questions':questions,'warnings':[],
            'round_table_form':form}

def build_round_pedestal(values, *, source, derived=()):
    w,h,t,p,b,s=(values[k] for k in MANUAL_FIELDS)
    if not (1<=p<=b<=w<=15000):
        raise ValueError('O pedestal não pode ser mais largo que a base, nem a base mais larga que o tampo.')
    if not (1<=s and 1<=t and 1<=h-s-t and h<=15000):
        raise ValueError('A altura total precisa acomodar o tampo, a base e o pedestal.')
    def part(name,d,z,z_size):
        return {'name':name,'shape':'cylinder','origin_mm':[(w-d)/2,(w-d)/2,z],
                'size_mm':[d,d,z_size]}
    pieces=[part('Base circular',b,0,s),part('Pedestal central',p,s,h-s-t),part('Tampo circular',w,h-t,t)]
    warnings=[f'{source}. Conferência da altura do pedestal: {h:g} − {s:g} − {t:g} = {h-s-t:g} mm.',
              'Curvas representadas por faces. Prévia de três peças; não valida estabilidade ou fixações.']
    if derived:
        warnings.insert(0, 'Cota calculada pela soma das alturas: ' + ', '.join(f'{MANUAL_FIELDS[k]} = {values[k]:g} mm' for k in derived) + '.')
    model={'unit':'mm','overall_mm':[w,w,h],'pieces':pieces,'questions':[],'warnings':warnings}
    parse_geometry(model)
    return {**model,'visual_draft':{'kind':'measured_parts','model':model}}


OUTLINE = re.compile(
    rf'\bmesa (?:de reuniao )?redonda\s+(?:medindo|mede|com)\s+({VALUE})\s+de diametro\s+'
    rf'(?:e|x|×)\s+({VALUE})\s+(?:de\s+)?altura\b'
)

def read_round_outline(texts):
    """Recover overall dimensions from catalogue prose, not construction geometry."""
    pairs=set()
    for src in texts:
        text=re.sub(r'\s+',' ',normalized(src[:5000]))
        for match in OUTLINE.finditer(text):
            values=[]
            for raw in match.groups():
                amount,unit=re.fullmatch(r'([0-9]+(?:[.,][0-9]+)?)\s*(mm|cm|m)',raw).groups()
                values.append(round(float(amount.replace(',','.'))*{'mm':1,'cm':10,'m':1000}[unit],6))
            if all(1<=v<=15000 for v in values):
                pairs.add(tuple(values))
    if len(pairs)!=1:
        return {}
    diameter,height=next(iter(pairs))
    return {'largura_mm':diameter,'profundidade_mm':diameter,'altura_mm':height}
