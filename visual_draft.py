"""Visual fallback only: validated partial geometry, measured envelope, or 2D reference."""
import math
from engine import parse_geometry

AXES=('largura_mm','profundidade_mm','altura_mm')
LABELS=('Largura','Profundidade','Altura')
ALIASES=(
 ('largura_mm','largura_total_mm','largura_total'),
 ('profundidade_mm','profundidade_total_mm','profundidade_total'),
 ('altura_mm','altura_total_mm','altura_total'),
)

def provisional(facts,known,blocked=(),candidate=None):
    """Prefer real draft parts only when general dimensions independently agree."""
    vol=facts.get('visual_volume') if isinstance(facts.get('visual_volume'),dict) else {}
    cab=facts.get('cabinet') if isinstance(facts.get('cabinet'),dict) else {}
    sizes=[]
    for key,names in zip(AXES,ALIASES):
        values=[v for src in (vol,cab) if (v:=src.get(key)) is not None]
        values.extend(known[name] for name in names if name in known)
        valid=all(isinstance(v,(int,float)) and not isinstance(v,bool) and 0<v<=15000 for v in values)
        sizes.append(values[0] if values and valid and max(values)-min(values)<=.5 and not set(names).intersection(blocked) else None)
    declared=candidate.get('overall_mm') if isinstance(candidate,dict) else None
    contradictory=isinstance(declared,(list,tuple)) and len(declared)==3 and any(
        ref is not None and (not isinstance(val,(int,float)) or isinstance(val,bool) or not math.isfinite(val) or abs(ref-val)>.5)
        for ref,val in zip(sizes,declared))
    if isinstance(candidate,dict) and isinstance(candidate.get('pieces'),list) and not contradictory:
        # Check each piece on its own. An invalid or unplaced piece should not
        # turn the rest into a solid envelope. Unknown external axes remain unknown.
        accepted=[]; seen=set()
        for p in candidate['pieces'][:250]:
            try:
                a=p['origin_mm']; shape=p['size_mm']
                parse_geometry({'unit':'mm','questions':[],'warnings':[],'overall_mm':shape,'pieces':[p]})
                ends=[a[i]+shape[i] for i in range(3)]
                if any(a[i]<-.5 or (sizes[i] is not None and ends[i]>sizes[i]+.5) for i in range(3)): continue
                if p['name'].casefold() in seen: continue
                seen.add(p['name'].casefold()); accepted.append(p)
            except (TypeError,ValueError,KeyError,IndexError,AttributeError): continue
        if accepted:
            try:
                bounds=[max(p['origin_mm'][i]+p['size_mm'][i] for p in accepted)-min(p['origin_mm'][i] for p in accepted) for i in range(3)]
                data={**candidate,'overall_mm':bounds,'questions':[],'pieces':accepted}
                parse_geometry(data)
                return {'kind':'partial','model':data,'missing':[label for label,x in zip(LABELS,sizes) if x is None]}
            except (TypeError,ValueError,KeyError,IndexError): pass
    if any(x is None for x in sizes):
        return {'kind':'reference','missing':[label for label,x in zip(LABELS,sizes) if x is None]}
    circular=facts.get('round_outline') is True and sizes[0]==sizes[1]
    shape='cylinder' if circular else 'box'
    data={'unit':'mm','questions':[],'warnings':[],'overall_mm':sizes,
          'pieces':[{'name':'Envelope externo (referência)', 'shape':shape, 'origin_mm':[0,0,0], 'size_mm':sizes}]}
    return {'kind':'envelope','model':data}
