"""Reconcile explicit X/Y/Z endpoints across three orthographic views.

This is the geometry layer, not a PDF parser. No paper coordinates, inferred
joinery or manufacturing defaults may enter this interface.
"""
from decimal import Decimal, InvalidOperation
from itertools import combinations

VIEWS={'frente':{'x','z'},'planta':{'x','y'},'corte':{'y','z'}}


def _number(n):
    if isinstance(n,bool):
        raise ValueError('Cota invalida')
    try:
        v=Decimal(str(n).replace(',','.'))
    except InvalidOperation as exc:
        raise ValueError('Cota invalida') from exc
    if not v.is_finite() or not 0<=v<=15000:
        raise ValueError('Cota fora do limite')
    return v


def reconcile(parts, views, confirmed=None):
    """Fuse explicit part endpoint observations. Returns a review model or issues.

    parts maps ids to names and normal/thickness axes. Each view maps ids to
    axis -> (start, end), where an omitted endpoint in the sheet is None.
    confirmed maps (id, axis) to a caller-verified thickness, never a guess.
    """
    def blocked(reason):
        return {'model':None, 'pending':[], 'conflicts':[reason]}
    if set(views)!=set(VIEWS) or not 1<=len(parts)<=40:
        return blocked('Faltam vistas ou a lista de pecas')
    if any(set(views[v])!=set(parts) for v in VIEWS):
        return blocked('As vistas nao usam os mesmos identificadores de peca')
    if any(not isinstance(x,(tuple,list)) or len(x)!=2 or not isinstance(x[0],str)
           or not x[0].strip() or x[1] not in ('x','y','z') for x in parts.values()):
        return blocked('A peca precisa de nome e eixo de espessura reconhecidos')
    if len({x[0] for x in parts.values()})!=len(parts):
        return blocked('Nomes de pecas repetidos')
    if any(set(axes)!=VIEWS[view] for view,rows in views.items() for axes in rows.values()):
        return blocked('Eixos fora da sua vista')
    confirmed=confirmed or {}
    items=[]
    pending=[]
    used=set()
    try:
        for key,(label,normal) in parts.items():
            starts=[]
            sizes=[]
            for axis in 'xyz':
                endpoints=[]
                for side in (0,1):
                    vals={_number(dim[axis][side]) for rows in views.values()
                          if axis in (dim:=rows[key]) and dim[axis][side] is not None}
                    if len(vals)>1:
                        return blocked(f'{label}: origens ou limites conflitantes no eixo {axis.upper()}')
                    endpoints.append(next(iter(vals),None))
                lo,hi=endpoints
                if lo is not None and hi is not None:
                    if hi<=lo:
                        return blocked(f'{label}: intervalo invalido no eixo {axis.upper()}')
                    if (key,axis) in confirmed and _number(confirmed[key,axis])!=hi-lo:
                        return blocked(f'{label}: resposta contradiz a cota no desenho')
                    if (key,axis) in confirmed:
                        used.add((key,axis))
                elif (lo is not None or hi is not None) and axis==normal:
                    if (key,axis) not in confirmed:
                        pending.append((key,axis,f'Qual e a espessura de {label.lower()}, em mm?'))
                        continue
                    used.add((key,axis))
                    t=_number(confirmed[key,axis])
                    if not Decimal('1')<=t<=Decimal('100'):
                        return blocked(f'{label}: espessura fora do limite')
                    if lo is None:lo=_number(hi-t)
                    else:hi=_number(lo+t)
                else:
                    pending.append((key,axis,f'Falta a posicao cotada de {label.lower()} no eixo {axis.upper()}.'))
                    continue
                if axis==normal and not 1<=hi-lo<=100:
                    return blocked(f'{label}: espessura fora do limite')
                starts.append(lo)
                sizes.append(hi-lo)
            if len(starts)==3:
                items.append((label,starts,sizes))
        if set(confirmed)!=used:
            return blocked('Resposta nao pertence a uma cota reconhecida')
    except (IndexError,TypeError,ValueError,AttributeError):
        return blocked('Cota ou evidencia invalida')
    if pending:
        return {'model':None,'pending':pending,'conflicts':[]}
    for (a,pa,sa),(b,pb,sb) in combinations(items,2):
        if all(max(pa[i],pb[i])<min(pa[i]+sa[i],pb[i]+sb[i]) for i in range(3)):
            return blocked(f'{a} e {b}: pecas se sobrepoem na montagem')
    products=[{'name':label,'shape':'box','origin_mm':list(map(float,p)),
               'size_mm':list(map(float,s))} for label,p,s in items]
    overall=[max(float(p[i]+s[i]) for _,p,s in items)-min(float(p[i]) for _,p,s in items)
             for i in range(3)]
    return {'model':{'unit':'mm','overall_mm':overall,'questions':[],
                     'warnings':['Modelo de revisao: sem encaixes, furos ou ferragens.'],
                     'pieces':products},'pending':[],'conflicts':[]}
