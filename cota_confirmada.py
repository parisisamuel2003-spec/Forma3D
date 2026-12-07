"""Verify native caption evidence per item; never accept an ungrounded AI dimension."""
from dataclasses import dataclass
import math
import re

from caption_panel import _MDF_POSTFIX_THICKNESS, _MDF_THICKNESS
from labelled_dimensions import normalized

AXES=('largura','altura','profundidade')
COUNT_NAME={'painel':'ganchos','gaveteiro':'gavetas','estante':'prateleiras'}
_COORD={'l':'largura','a':'altura','p':'profundidade'}
_TITLE=re.compile(r'^(?:[0-9]{1,2}(?:[.)-]\s*|\s+))?(painel|gaveteiro|estante)\b')
_NUM=r'[0-9]{1,5}(?:[.,][0-9]{1,3})?'
_UNIT=r'(?:mm|cm|m)(?![a-z0-9])'
_TOKEN=rf'({_NUM})\s*({_UNIT})?'
_SEP=r'\s*[x×]\s*'
_TUPLE=re.compile(rf'(?<![\w.,+-]){_TOKEN}{_SEP}{_TOKEN}(?:{_SEP}{_TOKEN})?')
_ORDER=re.compile(r'\s*\(\s*([lap](?:\s*(?:[x×]\s*)?[lap]){1,2})\s*\)')
_TUPLE_PREFIX=re.compile(r'^(?:dimensoes(?: externas)?\s*:\s*)?$')
_DIRECT=re.compile(rf'^(largura|altura|profundidade|espessura)(?:\s+(?:total|externa|da chapa))?\s*[:=]\s*({_NUM})\s*({_UNIT})(?=\s*(?:[.;]|$))')
_BACKGROUND=re.compile(r'\b(?:embalage(?:m|ns)|intern[ao]s?|porta|ferragem|gaveta|divisoria|recorte)\b')
_QTY=re.compile(r'(?<![\w.,+-])([0-9]{1,2})\s+(ganchos?|gavetas?|prateleiras?)\b')
_QTY_CHOICE=re.compile(r'\b[0-9]+\s*(?:a|ou|/|–|-)\s*[0-9]+\s+(?:ganchos?|gavetas?|prateleiras?)\b')
_FACTORS={'m':1000,'cm':10,'mm':1}


@dataclass(frozen=True)
class Confirmed:
    kind: str
    fields: dict
    source_rows: dict
    conflicts: tuple


def _mm(number,unit):
    if unit is None:
        return None
    # A dot followed by exactly three digits in millimeters can be a
    # grouping separator in a Brazilian drawing. Ask rather than interpret.
    if unit=='mm' and re.fullmatch(r'[0-9]{1,3}\.[0-9]{3}',number):
        return None
    value=round(float(number.replace(',','.'))*_FACTORS[unit],6)
    return value if 0<value<=15000 else None


def read_item(lines):
    """Read only the heading and its isolated, unambiguous dimensional notes."""
    if not lines or len(lines)>60 or sum(map(len,lines))>3000:
        return None
    rows=[normalized(s).strip() for s in lines if s.strip()]
    if not rows:
        return None
    titles=[(i,m) for i,row in enumerate(rows) if (m:=_TITLE.match(row))]
    if len(titles)!=1 or titles[0][0]!=0:
        return None
    kind=titles[0][1][1]
    quantity_key=COUNT_NAME[kind]
    indexed={k:{} for k in (*AXES,quantity_key)}
    def add(key,value,row):
        if value is not None:
            indexed[key].setdefault(value,set()).add(row)
    for i,row in enumerate(rows):
        # Cotas of an interior part or package are not the exterior.
        if not _BACKGROUND.search(row):
            for clause in row.split(';'):
                if m:=_DIRECT.match(clause.strip()):
                    key,n,u=m.groups()
                    if key!='espessura' or kind=='painel':
                        add('profundidade' if key=='espessura' else key,_mm(n,u),row)
        prefix_end=titles[0][1].end() if i==0 else 0
        tuples=list(_TUPLE.finditer(row))
        for m in tuples if len(tuples)==1 else ():
            prefix=row[prefix_end:m.start()].strip()
            if i==0:
                prefix=prefix.lstrip(':-').strip()
            if not _TUPLE_PREFIX.fullmatch(prefix):
                continue
            order=_ORDER.match(row,m.end())
            if not order:
                continue
            axes=re.sub(r'[\s×x]','',order[1])
            values=m.groups()
            if values[-2] is None:
                values=values[:4]
            if len(axes)*2!=len(values) or len(set(axes))!=len(axes):
                continue
            if len(axes)==2 and (kind!='painel' or set(axes)!=set('la')):
                continue
            # Only a common trailing unit is inherited.
            if values[-1] is None:
                continue
            for j,axis in enumerate(axes):
                n,u=values[2*j:2*j+2]
                add(_COORD[axis],_mm(n,u or values[-1]),row)
        if kind=='painel' and not _BACKGROUND.search(row):
            for regex in (_MDF_THICKNESS,_MDF_POSTFIX_THICKNESS):
                for n,u in regex.findall(row):
                    add('profundidade',_mm(n,u),row)
        if not _QTY_CHOICE.search(row) and (i==0 or re.match(r'^(?:(?:com|possui|contem)\s+)?[0-9]+\s+',row)):
            for n,key in _QTY.findall(row):
                if key.rstrip('s')==quantity_key.rstrip('s') and int(n)>0:
                    add(quantity_key,int(n),row)
    fields={}
    locations={}
    conflicts=[]
    for key,values in indexed.items():
        if len(values)==1:
            value,original=next(iter(values.items()))
            fields[key]=value
            locations[key]=tuple(sorted(original))
        elif len(values)>1:
            conflicts.append(key)
    return Confirmed(kind,fields,locations,tuple(conflicts))


def check_proposal(items,proposed,*,recover=False):
    """Check the same kind, item key, axis and value. Optionally recover clear evidence."""
    result={}
    audit={}
    for side,lines in items.items():
        evidence=read_item(lines)
        if not evidence:
            continue
        candidate=proposed.get(side,{})
        guesses=candidate.get('fields',{}) if candidate.get('kind')==evidence.kind else {}
        accepted={}
        matches=set()
        for key,value in evidence.fields.items():
            got=guesses.get(key)
            numeric=isinstance(got,(int,float)) and not isinstance(got,bool) and math.isfinite(got)
            if numeric and abs(got-value)<=0.05:
                matches.add(key)
            if recover or key in matches:
                accepted[key]=value
        missing=[k for k in AXES if k not in evidence.fields]
        result[side]={'kind':evidence.kind,'fields':accepted,'ask':missing}
        audit[side]={'blocked':sorted(k for k,v in guesses.items() if v is not None and k not in matches),
                     'conflicts':list(evidence.conflicts),
                     'evidence':{k:evidence.source_rows[k] for k in accepted}}
    return result,audit
