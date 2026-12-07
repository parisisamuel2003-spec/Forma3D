"""Independent footprint evidence from the reference, not from a model's guess."""
from dataclasses import dataclass
import re

from labelled_dimensions import normalized
from profile_geometry import cross, signed_area

# Language labels and descriptive clues, never a brand or dimensions hardcoded
# to a product. Repeated labels across sources are evidence of the same form.
FURNITURE=r'(?:tampo|bancada|balcao|mesa|estacao|console)'
FORM=re.compile(rf'\b{FURNITURE}(?:\s+\w+){{0,3}}\s+(?:em|formato\s+de|em\s+formato\s+de)\s*["\']?([lu])\b')
CURVE=re.compile(r'\b(?:semicircul\w*|arco cotado|tampo curv[oa]|frente curv[oa])\b')
ADD_CURVE_CONTEXT=re.compile(rf'\b(?:{FURNITURE}|contorno)\b')
TRAPEZOID=re.compile(r'\b(?:painel frontal trapezoidal|chapa trapezoidal unica)\b')
ASSEMBLY=re.compile(r'\b(?:dois tampos|dois modulos|dois paineis|modulo separado|retorno independente)\b')
WIDTH_GAP=re.compile(r'\blargura do braco (esquerdo|direito)\s+(?:nao (?:esta )?(?:cotad[ao]|indicad[ao]|informad[ao])|sem cota)\b')
SIDE_WIDTH=re.compile(r'\b(?:largura do )?braco\s+(esquerdo|direito)\s*(?:(?:tem|mede|de)\s+|[:=]\s*)?(\d+(?:[.,]\d+)?)\s*(mm|cm|m)\b')
DEPTH=re.compile(r'\bfaixa traseira\s*(?::|de|com)?\s*(\d+(?:[.,]\d+)?)\s*(mm|cm|m)\s*(?:de profundidade)?\b')
EXPLICIT_RETURN=re.compile(r'\bretorno\s+(?:a\s+)?(esquerda|direita)\b')

def millimetres(value,unit):
    return float(value.replace(',','.'))*{'mm':1,'cm':10,'m':1000}[unit]

@dataclass(frozen=True)
class Footprint:
    kind:str
    depth:float|None=None
    left:float|None=None
    right:float|None=None
    missing_side:str|None=None
    return_side:str|None=None

    def question(self):
        side=self.missing_side
        if side:
            return f'Qual é a largura do braço {side} do tampo, em mm?'
        if self.kind=='assembly':return 'Envie vistas cotadas dos módulos separados para confirmar as peças.'
        if self.kind=='trapezoid':return 'Envie a vista frontal cotada para confirmar o perfil inclinado.'
        return 'Envie uma vista superior cotada para confirmar o contorno do tampo.'

    def why(self):
        shape={'curve':'curvo','l':'em L','u':'em U','trapezoid':'inclinado','assembly':'composto de módulos'}.get(self.kind,'indicado')
        return f'O contorno {shape} da referência não foi confirmado. As cotas externas, sozinhas, não validam a forma.'

def identify(texts):
    forms=set();separate_modules=False
    hints={'depth':set(),'left':set(),'right':set(),'missing_side':set(),'return_side':set()}
    for source in texts:
        t=normalized(source.split('\nPosições de cotas',1)[0][:5000])
        t=re.sub(r'\s+',' ',t)
        marks=set(FORM.findall(t))
        top=bool(re.search(r'\btampo\b',t))
        has_return=EXPLICIT_RETURN.search(t)
        left='braco esquerdo' in t
        right='braco direito' in t
        if top and 'faixa traseira' in t and ('abertura na frente' in t or 'entrada aberta' in t) and left and right:
            marks.add('u')
        elif top and 'faixa traseira' in t and has_return and (left or right):
            marks.add('l')
        if CURVE.search(t) and ADD_CURVE_CONTEXT.search(t): marks.add('curve')
        if TRAPEZOID.search(t):marks.add('trapezoid')
        separate_modules|=bool(ASSEMBLY.search(t))
        forms.update(marks)
        if has_return: hints['return_side'].add(has_return[1])
        for m in WIDTH_GAP.finditer(t): hints['missing_side'].add(m[1])
        for m in SIDE_WIDTH.finditer(t):
            hints['left' if m[1]=='esquerdo' else 'right'].add(millimetres(m[2],m[3]))
        for m in DEPTH.finditer(t): hints['depth'].add(millimetres(m[1],m[2]))
    if not forms: return None
    if separate_modules and forms.intersection({'l','u'}):return Footprint('assembly')
    if len(forms)!=1: return Footprint('uncertain')
    h={key:next(iter(v)) for key,v in hints.items() if len(v)==1}
    # A clearly provided value from another view resolves explicitly missing
    # evidence only if that value is unambiguous.
    side=h.get('missing_side')
    if side and h.get('left' if side=='esquerdo' else 'right') is not None:
        h.pop('missing_side')
    return Footprint(next(iter(forms)),**h)

def same_outline(actual,expected,tol=.5):
    if len(actual)!=len(expected): return False
    n=len(actual)
    return any(all(abs(a-actual[(start+step*i)%n][0])<=tol and abs(b-actual[(start+step*i)%n][1])<=tol
                   for i,(a,b) in enumerate(expected))
               for start in range(n) for step in (-1,1))

def expected_profile(foot,w,d):
    depth=foot.depth
    if depth is None or not 0<depth<d: return None
    inner=d-depth
    if foot.kind=='l':
        if foot.return_side=='esquerda' and foot.left and 0<foot.left<w:
            return [(0,0),(foot.left,0),(foot.left,inner),(w,inner),(w,d),(0,d)]
        if foot.return_side=='direita' and foot.right and 0<foot.right<w:
            return [(0,inner),(w-foot.right,inner),(w-foot.right,0),(w,0),(w,d),(0,d)]
    elif foot.kind=='u' and foot.left and foot.right and 0<foot.left+foot.right<w:
        a,b=foot.left,w-foot.right
        return [(0,0),(a,0),(a,inner),(b,inner),(b,0),(w,0),(w,d),(0,d)]
    return None

def check_footprint(foot,parts,axes):
    """Check a supported, continuous worktop. Never certify unknown stock shapes."""
    if foot is None: return True
    if foot.kind=='uncertain' or foot.missing_side: return False
    # A matching bounding box is necessary, not proof of the inner shape.
    for p in parts:
        if not p.profile or p.profile.plane!='xy': continue
        pts=p.profile.points_mm
        w,d,t=p.size
        if t>=min(w,d)/2: continue
        height=axes.get('altura_mm')
        if height is not None and abs(p.xyz[2]+t-height)>.5: continue
        if any(axes.get(k) is not None and abs(axes[k]-v)>.5 for k,v in (
                ('largura_mm',w),('profundidade_mm',d))): continue
        # Remove redundant collinear points before checking corners.
        pts=tuple(q for i,q in enumerate(pts) if abs(cross(pts[i-1],q,pts[(i+1)%len(pts)]))>1e-6)
        if len(pts)<3: continue
        a=signed_area(pts)
        if abs(a)/(w*d)>.994: continue
        if foot.kind=='curve':
            # A straight-edged box, a few bevels or an L are not a documented
            # curved top. Only show such contours as an unverified reference.
            # General curve control points are not yet dimension-validated.
            continue
        expected=expected_profile(foot,w,d)
        # Do not approve an arbitrary concavity just because it looks L/U.
        if expected is not None and same_outline(pts,expected): return True
    return False


def single_l_slab(foot, texts, axes, reply=''):
    """Build only a single planar L slab with independent, explicit cotas."""
    if not foot or foot.kind!='l':
        return None
    w,d,h=(axes.get(k) for k in ('largura_mm','profundidade_mm','altura_mm'))
    if not all(isinstance(v,(float,int)) and 0<v<15000 for v in (w,d,h)):
        return None
    texts=[normalized(t.split('\nPosições de cotas',1)[0][:5000]) for t in texts]
    if any(re.search(r'\b(?:dois tampos|dois modulos|retorno independente|pes|apoios|gavetas|furos?|vazad\w*|arco|curv\w*)\b',t) for t in texts):
        return None
    ts={millimetres(m[1],m[2]) for t in texts for m in re.finditer(
        r'(?m)^\s*espessura da chapa\s*:\s*(\d+(?:[.,]\d+)?)\s*(mm|cm|m)\b',t)}
    if len(ts)!=1:
        return None
    thickness=next(iter(ts))
    if not (0<thickness<=100 and abs(h-thickness)<=.01):
        return None
    if foot.missing_side:
        from dataclasses import replace
        if foot.return_side!=('direita' if foot.missing_side=='direito' else 'esquerda'):
            return None
        prefix=foot.question()+':'
        values=set()
        for line in reply.splitlines():
            if line.strip().startswith(prefix):
                m=re.fullmatch(r'(\d+(?:[.,]\d+)?)\s*(mm|cm|m)?',line.strip()[len(prefix):].strip(),re.I)
                if m: values.add(millimetres(m[1],(m[2] or 'mm').lower()))
        if len(values)!=1:
            return None
        side='right' if foot.missing_side=='direito' else 'left'
        foot=replace(foot,missing_side=None,**{side:next(iter(values))})
    points=expected_profile(foot,w,d)
    if points is None:
        return None
    return [{'name':'Chapa com contorno em L','shape':'profile','origin_mm':[0,0,0],
             'size_mm':[w,d,thickness],'profile':{'plane':'xy','points_mm':points}}],[],[
             'Contorno construído pelas cotas externas, profundidade da faixa traseira e largura do retorno.',
             'Prévia da chapa única. Apoios e ferragens não estão incluídos.']
