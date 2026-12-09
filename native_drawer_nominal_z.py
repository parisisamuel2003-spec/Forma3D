"""Read optional nominal drawer-front Z values without manufacturing export."""
from decimal import Decimal
from math import hypot

import fitz


def _segments(page, frame):
    result=set()
    for path in page.get_drawings():
        color=path['color']
        if not color or max(color)>.13:
            continue
        for kind,*ends in path['items']:
            if kind!='l' or not all(e in frame for e in ends):
                continue
            a,b=sorted(tuple(round(v,2) for v in e) for e in ends)
            if a!=b:
                result.add((a,b))
    return result


def _tick(segments,x,y):
    return any(1.5<abs(a[0]-b[0])<9 and .72<abs((a[1]-b[1])/(a[0]-b[0]))<1.30
               and abs((a[0]+b[0])/2-x)<.19 and abs((a[1]+b[1])/2-y)<.19 for a,b in segments)


def _short_labels(segments, text, x, lo, hi):
    mid=(lo+hi)/2
    direct={v for v,box in text if 2<x-(box.x0+box.x1)/2<14
            and abs((box.y0+box.y1)/2-mid)<1.4}
    if len(direct)>1:
        return None
    leader=set()
    for a,b in segments:
        if abs(a[0]-x)>.11 or not lo+.18<a[1]<hi-.18 or not 7<b[0]-a[0]<32 or not 6<a[1]-b[1]<32:
            continue
        for c,d in segments:
            if hypot(b[0]-d[0],b[1]-d[1])>.15 or abs(c[0]-d[0])>.08 or not 8<d[1]-c[1]<29:
                continue
            # Its full rotated label sits just left of and inside the leader.
            leader.update(v for v,box in text if 1<d[0]-(box.x0+box.x1)/2<11
                          and c[1]-1<=box.y0<=box.y1<=d[1]+1)
    all_values=direct|leader
    if len(all_values)==1:
        return Decimal(all_values.pop().replace(',','.'))
    return None


def _extend_short(segments, text, x, lo, hi):
    if abs(hi-lo)<.14:
        return []
    spans=set()
    for a,b in segments:
        if abs(a[0]-x)>.08 or abs(b[0]-x)>.08:
            continue
        y0,y1=sorted((a[1],b[1]))
        if lo-.09<=y0<y1<=hi+.09 and 1.8<y1-y0<16 and all(_tick(segments,x,y) for y in (y0,y1)):
            spans.add((y0,y1))
    ordered=sorted(spans)
    gaps=[(lo,ordered[0][0]),*( (p[1],n[0]) for p,n in zip(ordered,ordered[1:]) ),(ordered[-1][1],hi)] if ordered else []
    if not gaps or any(abs(a-b)>.13 for a,b in gaps):
        return None
    result=[_short_labels(segments,text,x,a,b) for a,b in ordered]
    return result if all(v is not None and Decimal('.3')<=v<=35 for v in result) else None


def _face_bounds(page,frame,x,spans,segments):
    pieces=set()
    for path in page.get_drawings():
        color=path['color']
        if not color or max(color)>.13 or path['fill'] is not None:
            continue
        for item in path['items']:
            if item[0]=='re':
                box=item[1]
                if (box in frame and box.width>frame.width*.25 and
                    .014*frame.width<x-box.x1<.15*frame.width):
                    pieces.add(tuple(round(v,2) for v in box))
    shared=[]
    for top,bottom,_ in spans:
        seen=set()
        for a,c,b,d in pieces:
            if abs(c-top)>.17 or abs(d-bottom)>.17:
                continue
            if all(any(abs(p[1]-y)<.12 and abs(q[1]-y)<.12 and 0<=p[0]-b<7
                       and q[0]>x for p,q in segments) for y in (top,bottom)):
                seen.add((a,b))
        if len(seen)!=1:
            return False
        shared.extend(seen)
    return len(set(shared))==1


def read(page, frame, ruler, figure, chain, factor):
    """Return per-height face-low Z only if a printed chain closes the body datum."""
    x, spans=chain
    front_start,front_end=spans[0][0],spans[-1][1]
    segments=_segments(page,frame)
    if not _face_bounds(page,frame,x,spans,segments):
        return None
    # Reject a swapped printed label even when the multiset and total still
    # match. Proportions never provide a measurement or position.
    printed=[Decimal(v.replace(',','.')) for _,_,v in spans]
    if any(h<=0 for h in printed):
        return None
    proportions=[(high-low)/float(value) for (low,high,_),value in zip(spans,printed)]
    if max(proportions)>min(proportions)*1.045:
        return None
    totals=[]
    for raw,box,(a,b,_,u,_) in ruler:
        if abs(u)>.025 or not (4<a[0]-x<.22*frame.width and box in frame
                             and fitz.Point(a) in frame and fitz.Point(b) in frame):
            continue
        top,bottom=sorted((a[1],b[1]))
        if not (0<front_start-top<.14*frame.height and 0<bottom-front_end<.14*frame.height):
            continue
        def tied_to_body(y):
            # Checks a long contour stroke and the adjoining guide that reaches
            # the datum rail. This cannot pick the wheel/floor rail.
            guides=[]; body=[]
            for p,q in segments:
                if abs(p[1]-y)>.12 or abs(q[1]-y)>.12:
                    continue
                if p[0]<x<q[0] and q[0]>=a[0]-.3:
                    guides.append(p[0])
                if p[0]<x-frame.width*.19 and x-frame.width*.30<q[0]<x-.5:
                    body.append(q[0])
            return any(0<=left-right<7 for left in guides for right in body)
        if all(tied_to_body(y) for y in (top,bottom)):
            totals.append((raw,top,bottom))
    if len(totals)!=1:
        return None
    raw,top,bottom=totals[0]
    labels=[(raw,box) for raw,box,(dx,dy) in figure if abs(dx)<.04 and abs(dy)>.98 and box in frame]
    above=_extend_short(segments,labels,x,top,front_start)
    below=_extend_short(segments,labels,x,front_end,bottom)
    if not (above and below):
        return None
    heights=printed
    full=Decimal(raw.replace(',','.'))
    if sum([*above,*heights,*below])!=full:
        return None
    start=sum(below)
    result={}
    for height in reversed(heights):
        result.setdefault(height*factor,[]).append(start*factor)
        start+=height
    return {'body_mm':float(full*factor),
            'short_chain_mm':tuple(float(n*factor) for n in (*above,*below)),
            'by_height':{float(h):tuple(float(z) for z in values) for h,values in result.items()}}

