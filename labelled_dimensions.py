"""Conservative offline extraction of explicitly labelled furniture dimensions."""
import re
import unicodedata
from cabinet import input_fields

AXES=('largura_mm','altura_mm','profundidade_mm')
NAMES={'largura':AXES[0],'altura':AXES[1],'profundidade':AXES[2]}
VALUE=r'[0-9]+(?:[.,][0-9]+)?\s*(?:mm|cm|m)(?![a-z])'
LABEL=r'(largura|altura|profundidade)(?:\s+(?:total|externa))?'
SEPARATE=re.compile(rf'(?<![\w]){LABEL}\s*(?:[:=–-]\s*)?({VALUE})')
GROUP=re.compile(rf'(?P<axes>(?:largura|altura|profundidade)\s*[x×]\s*(?:largura|altura|profundidade)\s*[x×]\s*(?:largura|altura|profundidade))\s*[:=]\s*(?P<nums>[0-9]+(?:[.,][0-9]+)?(?:\s*(?:mm|cm|m))?\s*[x×]\s*[0-9]+(?:[.,][0-9]+)?(?:\s*(?:mm|cm|m))?\s*[x×]\s*{VALUE})')
EXCLUSION=re.compile(r'\b(intern[ao]s?|util|vao|nicho|divisoria|porta|modulo|prateleira|recorte|gaveta|lateral)\b')
TOKEN=r'[0-9]+(?:[.,][0-9]+)?'
UNIT=r'(?:mm|cm|m)'
TRIPLE=rf'{TOKEN}(?:\s*{UNIT})?\s*[x×]\s*{TOKEN}(?:\s*{UNIT})?\s*[x×]\s*{TOKEN}\s*{UNIT}'
AXIS_CODE={'c':'largura_mm','l':'largura_mm','p':'profundidade_mm','a':'altura_mm'}
ASSIGNED=re.compile(rf'\b(?:medidas do (?:produto|movel)|dimensoes(?: externas| do produto)?)\s*:\s*(?:(?P<prefix>[clpa]\s*[x×]\s*[clpa]\s*[x×]\s*[clpa])\s*[:=]?\s*|\((?P<pre>[clpa]\s*[x×]\s*[clpa]\s*[x×]\s*[clpa])\)\s*)?(?P<nums>{TRIPLE})(?:\s*\((?P<post>[clpa]\s*[x×]\s*[clpa]\s*[x×]\s*[clpa])\))?')
OPEN_CABINET=re.compile(r'^(?:armario|balcao)(?: (?:reto|retangular|baixo|aereo|alto))? (?:aberto|sem portas?)\.?$')
CABINET_TITLE=re.compile(r'^(?:[a-z0-9-]+ )?(?:armario|roupeiro|balcao)(?: (?:baixo|aereo|alto))? (?:c/\s*|com )?([0-9]{1,2})\s*(?:portas?|p)(?:\b|$)')
COMPLEX=re.compile(r'\b(gavetas?|curv[ao]s?|canto|inclinad[ao]s?|chanfrad[ao]s?|recortes?|modulos?|nichos?|armarios|correr|basculante|assimetria|desiguais)\b')

def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if not unicodedata.combining(c))

def extract(texts):
    """Never use unlabeled order, unitless numbers or internal dimensions."""
    possible={key:set() for key in AXES}; headings=set(); complex_seen=False
    for source in texts:
        txt=normalized(source[:5000])
        # Packaging dimensions never describe the assembled object.
        txt=re.split(r'(?im)^\s*[-•*]?\s*(?:peso e )?medidas da embalagem\b',txt,maxsplit=1)[0]
        complex_seen|=bool(COMPLEX.search(txt))
        txt=re.sub(rf'(?m)^((?:largura|altura|profundidade)(?: total| externa)?)\s*[:=]?\s*\n[ \t]*(?={VALUE})',r'\1: ',txt)
        for m in ASSIGNED.finditer(txt):
            code=m['pre'] or m['prefix'] or m['post']
            if not code: continue
            keys=[AXIS_CODE[x] for x in re.split(r'\s*[x×]\s*',code)]
            if set(keys)!=set(AXES): continue
            values=re.split(r'\s*[x×]\s*',m['nums'])
            unit=re.search(r'(mm|cm|m)$',values[-1])[1]
            for key,raw in zip(keys,values):
                if not re.search('[a-z]$',raw): raw+=unit
                try: possible[key].add(input_fields({key:raw})[key])
                except ValueError: pass
        for line in txt.splitlines():
            line=line.strip()
            h=re.fullmatch(r'(?:armario (?:reto|retangular))\s*(?:[:;,–-]\s*|com\s+)([0-9]{1,2})\s*portas?(?:\s+iguais)?[.]?',line)
            if h: headings.add(int(h[1]))
            elif OPEN_CABINET.fullmatch(line.strip(' -•*')): headings.add(0)
            else:
                h=CABINET_TITLE.match(line.strip(' -•*'))
                if h: headings.add(int(h[1]))
            for m in GROUP.finditer(line):
                axes=re.split(r'\s*[x×]\s*',m['axes'])
                values=re.split(r'\s*[x×]\s*',m['nums'])
                unit=re.search(r'(mm|cm|m)$',values[-1])[1]
                if len(set(axes))!=3 or EXCLUSION.search(line[:m.start()]): continue
                for k,raw in zip(axes,values):
                    if not re.search('[a-z]$',raw): raw+=unit
                    try: possible[NAMES[k]].add(input_fields({NAMES[k]:raw})[NAMES[k]])
                    except ValueError: pass
            for part in re.split(r'[;|]|,(?=\s*[a-z])',line):
                for m in SEPARATE.finditer(part):
                    if EXCLUSION.search(part): continue
                    # Labels need to be unambiguously for the object, not a sentence fragment.
                    if part[:m.start()].strip(' -•:') not in ('','medidas','dimensoes','dimensoes externas','medidas externas'): continue
                    k=NAMES[m[1]]
                    try: possible[k].add(input_fields({k:m[2]})[k])
                    except ValueError: pass
    seen={k:next(iter(v)) for k,v in possible.items() if len(v)==1}
    conflict={k for k,v in possible.items() if len(v)>1}
    count=next(iter(headings)) if len(headings)==1 else None
    return seen,conflict,count if count is not None and 0<=count<=30 and not complex_seen else None

def back_panel(texts):
    """Read explicit rear-panel notes only, never exterior depth."""
    values=set()
    label=r'(?:fundo(?: traseiro)?|painel traseiro)'
    for source in texts:
        for line in normalized(source[:5000]).splitlines():
            line=line.strip().lstrip('-•* ').rstrip('.')
            if re.fullmatch(rf'(?:sem {label}|{label}\s*[:=–-]\s*(?:nao|ausente))',line):
                values.add(0)
            m=re.fullmatch(rf'(?:espessura (?:do )?)?{label}\s*(?:[:=–-]\s*)?(?:(?:em\s+)?(?:mdp|mdf|hdf|compensado)\s+)?(?:de\s+)?({VALUE})',line)
            if m:
                try: values.add(input_fields({'fundo_mm':m[1]})['fundo_mm'])
                except ValueError: pass
    return next(iter(values)) if len(values)==1 else None, len(values)>1

def panel_thicknesses(texts):
    """Broad structure thickness and distinct top thickness when explicitly stated."""
    result={}
    for key,part in (('chapa_mm','estrutura'),('tampo_mm','tampo')):
        seen=set()
        for source in texts:
            for line in normalized(source[:5000]).splitlines():
                m=re.match(rf'^\s*[-•*]?\s*{part}\s+(?:em\s+)?(?:mdp|mdf|tamburato)\s+(?:de\s+)?({VALUE})',line)
                if m:
                    try: seen.add(input_fields({key:m[1]})[key])
                    except (KeyError,ValueError): pass
        if len(seen)==1: result[key]=next(iter(seen))
    return result
)
CABINET_TITLE=re.compile(r'^(?:[a-z0-9-]+ )?(?:armario|roupeiro|balcao)(?: (?:baixo|aereo|alto))? (?:c/\s*|com )?([0-9]{1,2})\s*(?:portas?|p)(?:\b|$)')
COMPLEX=re.compile(r'\b(gavetas?|curv[ao]s?|canto|inclinad[ao]s?|chanfrad[ao]s?|recortes?|modulos?|nichos?|armarios|correr|basculante|assimetria|desiguais)\b')

def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if not unicodedata.combining(c))

def extract(texts):
    """Never use unlabeled order, unitless numbers or internal dimensions."""
    possible={key:set() for key in AXES}; headings=set(); complex_seen=False
    for source in texts:
        txt=normalized(source[:5000])
        # Packaging dimensions never describe the assembled object.
        txt=re.split(r'(?im)^\s*[-•*]?\s*(?:peso e )?medidas da embalagem\b',txt,maxsplit=1)[0]
        complex_seen|=bool(COMPLEX.search(txt))
        txt=re.sub(rf'(?m)^((?:largura|altura|profundidade)(?: total| externa)?)\s*[:=]?\s*\n[ \t]*(?={VALUE})',r'\1: ',txt)
        for m in ASSIGNED.finditer(txt):
            code=m['pre'] or m['prefix'] or m['post']
            if not code: continue
            keys=[AXIS_CODE[x] for x in re.split(r'\s*[x×]\s*',code)]
            if set(keys)!=set(AXES): continue
            values=re.split(r'\s*[x×]\s*',m['nums'])
            unit=re.search(r'(mm|cm|m)$',values[-1])[1]
            for key,raw in zip(keys,values):
                if not re.search('[a-z]$',raw): raw+=unit
                try: possible[key].add(input_fields({key:raw})[key])
                except ValueError: pass
        for line in txt.splitlines():
            line=line.strip()
            h=re.fullmatch(r'(?:armario (?:reto|retangular))\s*(?:[:;,–-]\s*|com\s+)([0-9]{1,2})\s*portas?(?:\s+iguais)?[.]?',line)
            if h: headings.add(int(h[1]))
            else:
                h=CABINET_TITLE.match(line.strip(' -•*'))
                if h: headings.add(int(h[1]))
            for m in GROUP.finditer(line):
                axes=re.split(r'\s*[x×]\s*',m['axes'])
                values=re.split(r'\s*[x×]\s*',m['nums'])
                unit=re.search(r'(mm|cm|m)$',values[-1])[1]
                if len(set(axes))!=3 or EXCLUSION.search(line[:m.start()]): continue
                for k,raw in zip(axes,values):
                    if not re.search('[a-z]$',raw): raw+=unit
                    try: possible[NAMES[k]].add(input_fields({NAMES[k]:raw})[NAMES[k]])
                    except ValueError: pass
            for part in re.split(r'[;|]|,(?=\s*[a-z])',line):
                for m in SEPARATE.finditer(part):
                    if EXCLUSION.search(part): continue
                    # Labels need to be unambiguously for the object, not a sentence fragment.
                    if part[:m.start()].strip(' -•:') not in ('','medidas','dimensoes','dimensoes externas','medidas externas'): continue
                    k=NAMES[m[1]]
                    try: possible[k].add(input_fields({k:m[2]})[k])
                    except ValueError: pass
    seen={k:next(iter(v)) for k,v in possible.items() if len(v)==1}
    conflict={k for k,v in possible.items() if len(v)>1}
    count=next(iter(headings)) if len(headings)==1 else None
    return seen,conflict,count if count is not None and 1<=count<=30 and not complex_seen else None

def back_panel(texts):
    """Read explicit rear-panel notes only, never exterior depth."""
    values=set()
    label=r'(?:fundo(?: traseiro)?|painel traseiro)'
    for source in texts:
        for line in normalized(source[:5000]).splitlines():
            line=line.strip().lstrip('-•* ').rstrip('.')
            if re.fullmatch(rf'(?:sem {label}|{label}\s*[:=–-]\s*(?:nao|ausente))',line):
                values.add(0)
            m=re.fullmatch(rf'(?:espessura (?:do )?)?{label}\s*(?:[:=–-]\s*)?(?:(?:em\s+)?(?:mdp|mdf|hdf|compensado)\s+)?(?:de\s+)?({VALUE})',line)
            if m:
                try: values.add(input_fields({'fundo_mm':m[1]})['fundo_mm'])
                except ValueError: pass
    return next(iter(values)) if len(values)==1 else None, len(values)>1

def panel_thicknesses(texts):
    """Broad structure thickness and distinct top thickness when explicitly stated."""
    result={}
    for key,part in (('chapa_mm','estrutura'),('tampo_mm','tampo')):
        seen=set()
        for source in texts:
            for line in normalized(source[:5000]).splitlines():
                m=re.match(rf'^\s*[-•*]?\s*{part}\s+(?:em\s+)?(?:mdp|mdf|tamburato)\s+(?:de\s+)?({VALUE})',line)
                if m:
                    try: seen.add(input_fields({key:m[1]})[key])
                    except (KeyError,ValueError): pass
        if len(seen)==1: result[key]=next(iter(seen))
    return result
