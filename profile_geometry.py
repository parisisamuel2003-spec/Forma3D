"""Simple planar polygon extrusions. No guessed geometry and no inner holes."""
from dataclasses import dataclass
import math

EPS=1e-7
# Bounded to keep profile validation and triangulation inexpensive.
MAX_PROFILE_VERTICES=96
PLANES={'xy':(0,1,2),'xz':(0,2,1),'yz':(1,2,0)}

def cross(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])

def on_segment(a,b,p):
    return abs(cross(a,b,p))<=EPS and all(min(a[i],b[i])-EPS<=p[i]<=max(a[i],b[i])+EPS for i in (0,1))

def segments_intersect(a,b,c,d):
    tests=(cross(a,b,c),cross(a,b,d),cross(c,d,a),cross(c,d,b))
    s,t,u,v=tests
    if ((s>EPS and t<-EPS) or (s<-EPS and t>EPS)) and ((u>EPS and v<-EPS) or (u<-EPS and v>EPS)):return True
    return on_segment(a,b,c) or on_segment(a,b,d) or on_segment(c,d,a) or on_segment(c,d,b)

def signed_area(points):
    return sum(p[0]*q[1]-p[1]*q[0] for p,q in zip(points,points[1:]+points[:1]))/2

def triangulate(points):
    remaining=list(range(len(points))); caps=[]
    while len(remaining)>3:
        for i,b in enumerate(remaining):
            a,c=remaining[i-1],remaining[(i+1)%len(remaining)]
            triangle=(points[a],points[b],points[c])
            if cross(*triangle)<=EPS:continue
            if any(all(cross(s,t,points[j])>=-EPS for s,t in zip(triangle,triangle[1:]+triangle[:1]))
                   for j in remaining if j not in (a,b,c)):continue
            caps.append((a,b,c));remaining.pop(i);break
        else:raise ValueError('Não consegui validar a superfície do perfil.')
    caps.append(tuple(remaining))
    return tuple(caps)

@dataclass(frozen=True)
class Profile:
    plane:str
    points_mm:tuple
    caps:tuple
    def vertices(self,origin,size):
        u,v,w=PLANES[self.plane]
        out=[]
        for t in (0,size[w]):
            for a,b in self.points_mm:
                p=list(origin);p[u]+=a;p[v]+=b;p[w]+=t;out.append(tuple(p))
        return out
    @property
    def faces(self):
        n=len(self.points_mm)
        faces=[tuple(reversed(f)) for f in self.caps]+[tuple(i+n for i in f) for f in self.caps]
        faces.extend((i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n))
        return tuple(tuple(reversed(f)) for f in faces) if self.plane=='xz' else tuple(faces)
    def to_data(self):
        return {'plane':self.plane,'points_mm':self.points_mm}

def read_profile(data,size):
    if not isinstance(data,dict) or data.get('plane') not in PLANES:raise ValueError('Perfil precisa indicar o plano xy, xz ou yz.')
    raw=data.get('points_mm')
    if not isinstance(raw,(list,tuple)) or not 3<=len(raw)<=MAX_PROFILE_VERTICES:raise ValueError(f'Perfil precisa de 3 a {MAX_PROFILE_VERTICES} vértices.')
    u,v,_=PLANES[data['plane']]
    points=[]
    for p in raw:
        if not isinstance(p,(list,tuple)) or len(p)!=2 or any(isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) for x in p):
            raise ValueError('Vértice inválido no perfil.')
        if any(x<-EPS or x>size[axis]+EPS for x,axis in zip(p,(u,v))):
            raise ValueError('O perfil ultrapassa as cotas da peça.')
        points.append(tuple(float(x) for x in p))
    if points[0]==points[-1]:points.pop()
    if len(points)<3 or len(set(points))!=len(points):raise ValueError('O perfil tem vértices repetidos.')
    if any(abs(min(p[j] for p in points))>.001 or abs(max(p[j] for p in points)-size[axis])>.001 for j,axis in enumerate((u,v))):
        raise ValueError('Os limites do perfil não correspondem a size_mm.')
    n=len(points)
    for i in range(n):
        if abs(cross(points[i-1],points[i],points[(i+1)%n]))<=EPS and not on_segment(points[i-1],points[(i+1)%n],points[i]):
            raise ValueError('O perfil volta sobre a mesma borda.')
        for j in range(i+2,n):
            if i==0 and j==n-1:continue
            if segments_intersect(points[i],points[(i+1)%n],points[j],points[(j+1)%n]):
                raise ValueError('O contorno tem linhas que se cruzam ou se tocam.')
    points=[p for i,p in enumerate(points) if abs(cross(points[i-1],p,points[(i+1)%n]))>EPS]
    if len(points)<3 or abs(signed_area(points))<=EPS:raise ValueError('Perfil sem área válida.')
    if signed_area(points)<0:points.reverse()
    outline=tuple(points)
    return Profile(data['plane'],outline,triangulate(outline))
