"""Visual fallback only: validated partial geometry, measured envelope, or 2D reference."""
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
    if any(x is None for x in sizes):
        return {'kind':'reference','missing':[label for label,x in zip(LABELS,sizes) if x is None]}
    if isinstance(candidate,dict) and candidate.get('pieces'):
        try:
            if len(candidate.get('overall_mm',()))!=3 or any(abs(x-y)>.5 for x,y in zip(sizes,candidate['overall_mm'])): raise ValueError()
            parts=candidate['pieces']
            if not isinstance(parts,list) or not 1<=len(parts)<=250: raise ValueError()
            lo=[];hi=[]
            for i,size in enumerate(sizes):
                a=min(p['origin_mm'][i] for p in parts)
                b=max(p['origin_mm'][i]+p['size_mm'][i] for p in parts)
                if a<-.5 or b>size+.5: raise ValueError()
                lo.append(a);hi.append(b)
            # A single verified shelf needn't span the full cabinet to remain visible.
            data={**candidate,'overall_mm':[b-a for a,b in zip(lo,hi)],'questions':[]}
            parse_geometry(data)
            return {'kind':'partial','model':data}
        except (TypeError, ValueError, KeyError, IndexError): pass
    data={'unit':'mm','questions':[],'warnings':[],'overall_mm':sizes,
          'pieces':[{'name':'Envelope externo (referência)', 'shape':'box', 'origin_mm':[0,0,0], 'size_mm':sizes}]}
    return {'kind':'envelope','model':data}
