"""Conservative evidence for one dimensioned bottom-corner side detail.

Never derives assembly, fit or position from a drawing. Nonmatching,
non-scale, raster or ambiguous details leave the input blank.
"""
import re
from math import isclose

from shelf_chain_assembly_review import inches


def _close(a,b,t):
    return abs(a-b)<=t


def _coordinates(values):
    groups=[]
    for n in sorted(values):
        if groups and _close(groups[-1][0],n,.35):
            groups[-1].append(n)
        else:
            groups.append([n])
    return [sum(g)/len(g) for g in groups]


def _corners(path):
    seg=path['items']
    if path['type']!='fs' or len(seg)!=6 or any(s[0]!='l' for s in seg):
        return None
    if any(a[2].distance_to(b[1])>.35 for a,b in zip(seg,seg[1:]+seg[:1])):
        return None
    if any(min(abs(s[1].x-s[2].x),abs(s[1].y-s[2].y))>.35 for s in seg):
        return None
    pts=[s[1] for s in seg]
    xs,ys=(_coordinates([p[k] for p in pts]) for k in (0,1))
    if len(xs)!=3 or len(ys)!=3:
        return None
    grid={(min(range(3),key=lambda j:abs(xs[j]-p.x)),
           min(range(3),key=lambda j:abs(ys[j]-p.y))) for p in pts}
    right={(0,0),(2,0),(2,1),(1,1),(1,2),(0,2)}
    if grid==right:
        return (xs[1],xs[2]),ys,True
    if grid=={(2-x,y) for x,y in right}:
        return (xs[0],xs[1]),ys,False
    return None


def _measure(lines, predicate):
    found=[]
    for line in lines:
        if not predicate(line):
            continue
        if metric:=re.fullmatch(r'(\d{1,3}(?:[,.]\d{1,5})?)\s*mm',line.text,re.I):
            n=float(metric[1].replace(',','.'))
            if n>0:
                found.append(n)
            continue
        try:
            n=inches(re.sub(r'\s+"','"',line.text))
        except ValueError:
            continue
        found.append(float(n*127/5))
    return found[0] if len(found)==1 else None


def _tip(path,axis,value,direction,tolerance):
    """Require a pointed filled mark, not a square badge or a border."""
    points={(p.x,p.y) for segment in path['items'] if segment[0] in ('l','c')
            for p in (segment[1],segment[-1])}
    if len(points)<3:
        return False
    along=lambda p:direction*(p[axis]-value)
    near=[p for p in points if abs(along(p))<=tolerance]
    if len(near)!=1 or any(along(p)<-tolerance for p in points):
        return False
    cross=near[0][1-axis]
    spread=[p[1-axis]-cross for p in points if along(p)>tolerance]
    return min(spread,default=0)<-.35 and max(spread,default=0)>.35


def extract(page, lines, *, side_number, side_thickness_mm, end_thickness_mm):
    if page.rotation:
        return None
    titles=[s for s in lines if s.text.casefold() in ('drawer side','lateral da gaveta')]
    subtitles=[s for s in lines if s.text.casefold() in ('(top view)','(vista superior)')]
    if len(titles)!=1 or len(subtitles)!=1:
        return None
    title,sub=titles[0],subtitles[0]
    u=title.font
    if not (0<sub.baseline-title.baseline<2*u and _close(sub.left,title.left,u)):
        return None
    paths=page.get_drawings()
    if len(paths)>3000:
        return None
    found=[]
    for shape in paths:
        box=shape['rect']
        if not (0<box.y0-sub.baseline<2*u and box.x0<=title.left+u and box.x1>=title.right-u):
            continue
        if not (outline:=_corners(shape)):
            continue
        (a,b),(top,middle,bottom),right=outline
        if not (min(b-a,middle-top,bottom-middle)>3 and max(b-a,bottom-top)<12*u):
            continue
        # The side item identifier is required inside the remaining stock.
        if sum(s.text==str(side_number) and box.x0<s.left and s.right<box.x1 and
               top<s.baseline<middle+u/2 for s in lines)!=1:
            continue
        def near_depth(s):
            gap=s.left-b if right else a-s.right
            return 0<gap<u and middle<s.baseline<bottom
        run=_measure(lines,lambda s: a<s.left<s.right<b and bottom<s.baseline<bottom+2*u)
        depth=_measure(lines,near_depth)
        if run is None or depth is None or not _close(run,end_thickness_mm,.01):
            continue
        scale=(bottom-top)/side_thickness_mm
        if not (0<depth<side_thickness_mm and isclose((b-a)/run,scale,rel_tol=.06)
                and isclose((bottom-middle)/depth,scale,rel_tol=.06)):
            continue
        # Both dimension axes need TWO distinct end marks, aligned to the
        # notch extents and outside the stock (not a nearby unrelated note).
        marks=[p for p in paths if p['type'] in ('f','fs') and
               3<=len(p['items'])<=5 and 0<p['rect'].width<u and 0<p['rect'].height<u]
        hz=[p for p in marks if bottom<p['rect'].y0 and p['rect'].y1<bottom+2*u]
        vt=[p for p in marks if (b<p['rect'].x0<b+u if right else a-u<p['rect'].x1<a)]
        tolerance=max(.35,u*.07)
        hm=[{j for j,p in enumerate(hz) if _tip(p,0,n,direction,tolerance)}
            for n,direction in ((a,1),(b,-1))]
        vm=[{j for j,p in enumerate(vt) if _tip(p,1,n,direction,tolerance)}
            for n,direction in ((middle,-1),(bottom,1))]
        if any(len(group)!=1 for group in hm+vm) or hm[0]==hm[1] or vm[0]==vm[1]:
            continue
        h0,h1=(hz[next(iter(group))]['rect'] for group in hm)
        v0,v1=(vt[next(iter(group))]['rect'] for group in vm)
        if not (_close(h0.y0+h0.y1,h1.y0+h1.y1,2*tolerance)
                and _close(v0.x0+v0.x1,v1.x0+v1.x1,2*tolerance)):
            continue
        found.append(dict(page=page.number+1,side_number=side_number,depth_mm=depth,run_mm=run,
                          source='native_drawer_side_top_view'))
    return found[0] if len(found)==1 else None
