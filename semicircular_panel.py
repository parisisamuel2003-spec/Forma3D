"""A single, explicitly cotated semicircular top, never an arbitrary curve."""
import math
import re

from labelled_dimensions import VALUE
from part_recovery import box, data_for, mm
from profile_geometry import MAX_PROFILE_VERTICES
from single_panel import lines_for

TITLE = re.compile(r'^(?:tampo (?:unico )?semicircular|chapa semicircular unica)\.?$')
VIEWS = {'vista superior', 'vista frontal', 'vista lateral'}
LABELS = {
    'radius': r'(?:raio(?: do tampo)?|profundidade(?: total)?)',
    'diameter': r'(?:diametro(?: do tampo)?|largura(?: total)?)',
    'thickness': r'(?:espessura(?: (?:do tampo|da chapa))?|altura total)',
}
QUESTIONS = {
    'radius': 'Qual é o raio do tampo semicircular, em mm?',
    'thickness': 'Qual é a espessura do tampo semicircular, em mm?',
}
ERROR_MM = 0.25

def evidence(raw):
    rows = lines_for(raw)
    if sum(bool(TITLE.fullmatch(row)) for row in rows) != 1:
        return None
    found = {key:set() for key in LABELS}
    for row in rows:
        if row in VIEWS or TITLE.fullmatch(row):
            continue
        for key,label in LABELS.items():
            match = re.fullmatch(rf'{label}\s*[:=–-]\s*({VALUE})\.?',row)
            if match:
                try:
                    found[key].add(mm(match[1]))
                except ValueError:
                    return None
                break
        else:
            # Other pieces, bores, irregular arcs and unreadable rows may not
            # be silently reinterpreted as the simple single solid.
            return None
    if any(len(vals)>1 for vals in found.values()):
        return None
    vals = {key: next(iter(v)) for key,v in found.items() if v}
    if 'diameter' in vals:
        derived = vals.pop('diameter')/2
        if 'radius' in vals and abs(vals['radius']-derived) > 1e-6:
            return None
        vals['radius'] = derived
    return vals

def answer(base, instructions):
    values = dict(base)
    for key,question in QUESTIONS.items():
        if key in base:
            continue
        prefix = question+':'
        found = set()
        for row in instructions.splitlines():
            if row.strip().startswith(prefix):
                value = row.strip()[len(prefix):].strip()
                if re.fullmatch(VALUE, value, re.I):
                    try:
                        found.add(mm(value))
                    except ValueError:
                        pass
        if len(found)==1:
            values[key]=found.pop()
    return values

def model(values):
    missing = [q for k,q in QUESTIONS.items() if k not in values]
    if missing:
        return {'unit':'mm','questions':missing,'warnings':['Somente o tampo semicircular foi identificado.'],
                'overall_mm':[],'pieces':[]}
    r,t = values['radius'],values['thickness']
    if not (30<=r<=1500 and 1<=t<=100 and t<r/2):
        return None
    count = max(8,math.ceil(math.pi/(2*math.acos(1-ERROR_MM/r))))
    count += count%2
    if count+1>MAX_PROFILE_VERTICES:
        return None
    points = [(r+r*math.cos(math.pi*i/count),r*math.sin(math.pi*i/count))
              for i in range(count+1)]
    points[0],points[count//2],points[-1]=(2*r,0),(r,r),(0,0)
    p=box('Tampo semicircular',(0,0,0),(2*r,r,t))
    p.update(shape='profile',profile={'plane':'xy','points_mm':points})
    result = data_for([p],['Prévia de um tampo semicircular único. O arco é representado por segmentos, com desvio máximo de 0,25 mm. Ferragens e usinagem não incluídas.'])
    return {**result,'visual_draft':{'kind':'measured_parts','model':result}}
