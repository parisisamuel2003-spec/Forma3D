"""Experimental ranking of a text box against candidate dimension lines.

Geometry is already extracted by the caller. This module does not read images,
choose a value, or authorize a CAD export. Inference uses only the stdlib.
"""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class Label:
    x:float
    y:float
    height:float
    angle:float

@dataclass(frozen=True)
class Line:
    x1:float
    y1:float
    x2:float
    y2:float
    ends:int   # 0, 1 or 2 visible dimension markers, from independent evidence

def features(label,line):
    dx,dy=line.x2-line.x1,line.y2-line.y1
    length=math.hypot(dx,dy)
    if length<1 or label.height<1 or line.ends not in (0,1,2):
        raise ValueError('Invalid line or label')
    sx,sy=label.x-(line.x1+line.x2)/2,label.y-(line.y1+line.y2)/2
    along=(sx*dx+sy*dy)/length
    across=abs((sx*dy-sy*dx)/length)/label.height
    relative=abs(along)/(length/2)
    off=max(0,abs(along)-length/2)/label.height
    alignment=abs(math.cos(label.angle)*dx/length+math.sin(label.angle)*dy/length)
    clip=lambda v: min(12.,v)
    return (clip(across),clip(abs(across-0.85)),clip(relative),clip(off),
            1-alignment,clip(label.height/length),line.ends/2,
            (line.ends/2)*min(3.,across),min(2.,relative)*(1-alignment),
            max(0.,1-across/.35))

def rule(label,line):
    across,_,mid,off,direction,_,end,_,_,_=features(label,line)
    return -across-2*off-.55*mid-.5*direction+.65*end

def score(f,model):
    z=model['bias']+sum(w*(v-m)/s for w,v,m,s in zip(model['weights'],f,model['mean'],model['scale'],strict=True))
    return 1/(1+math.exp(-max(-60,min(60,z))))

def rank(label,lines,model):
    if len(lines)<2:
        return None
    order=sorted(((score(features(label,line),model),i) for i,line in enumerate(lines)),reverse=True)
    first,second=order[:2]
    cutoff,gap=model['threshold']
    if first[0]>=cutoff and first[0]-second[0]>=gap:
        return first[1]
    return None
