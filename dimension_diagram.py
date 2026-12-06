"""Read a bounded family of color-coded axonometric dimension diagrams.

The cues infer axis *roles*, not physical scale. This route is preview only.
"""
import math, re
from cabinet import input_fields

def visible_axes(im,ocr):
    import numpy as np
    from PIL import Image, ImageOps
    work=im.convert('RGB')
    work.thumbnail((1000,1000))
    w,h=work.size
    if min(w,h)<480: return {}
    a=np.asarray(work,dtype=np.int16)
    blue=(a[:,:,2]-a[:,:,0]>=23)&(a[:,:,2]-a[:,:,1]>=12)
    if not 100 <= blue.sum() <= w*h*.06: return {}
    pts=set(zip(*np.where(blue)))
    horizontal=[]; vertical=[]
    while pts:
        region=[pts.pop()]
        for y,x in region:
            for dy,dx in ((-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)):
                q=y+dy,x+dx
                if q in pts: pts.remove(q); region.append(q)
        if len(region)<100: continue
        p=np.array(region); ya,xa=p.min(0); yb,xb=p.max(0); dx,dy=xb-xa,yb-ya
        if dx>w*.45 and dy<h*.14: horizontal.append((p,ya,xa,yb,xb))
        if dy>h*.45 and dx<w*.05: vertical.append((p,ya,xa,yb,xb))
    # This style has one exterior two-segment rail and one exterior vertical rail.
    if len(horizontal)!=1 or len(vertical)!=1: return {}
    p,ya,xa,yb,xb=horizontal[0]
    _,vya,vxa,vyb,vxb=vertical[0]
    if ya>h*.22 or not (-h*.05 < vya-yb < h*.14) or vxa<xb-w*.10: return {}
    X=np.arange(xa+5,xb-4)
    vals=np.array([np.median(y) if len(y:=p[p[:,1]==x,0]) else np.nan for x in X])
    valid=np.isfinite(vals);X,vals=X[valid],vals[valid]
    if len(X)<(xb-xa)*.8:return {}
    candidates=[]
    for x in range(int(xa+(xb-xa)*.18),int(xb-(xb-xa)*.18),3):
        s=X<x
        l=np.polyfit(X[s],vals[s],1); r=np.polyfit(X[~s],vals[~s],1)
        rms=np.mean(np.r_[(np.polyval(l,X[s])-vals[s])**2,(np.polyval(r,X[~s])-vals[~s])**2])
        candidates.append((rms,x,l,r))
    err,k,l,r=min(candidates,key=lambda q:q[0])
    if err>16 or abs(np.polyval(l,k)-np.polyval(r,k))>h*.018:return {}
    sa,sb=float(l[0]),float(r[0]); la,lb=k-xa,xb-k
    if not (sa<0<sb and abs(sa-sb)>.13 and la>lb*1.45 and abs(sa)<abs(sb)*.70):return {}
    # Sample only nearby metric labels, outside the drawing and without the rails.
    mask=Image.fromarray(np.where(blue,0,255).astype(np.uint8))
    def read(key,box,rot=0):
        view=mask.crop(tuple(map(int,box)))
        view=view.rotate(rot,expand=True,fillcolor=255) if rot else view
        box_ink=ImageOps.invert(view).getbbox()
        if box_ink: view=ImageOps.expand(view.crop(box_ink),border=14,fill=255)
        txt=ocr(view.convert('RGB')).split('\nPosições',1)[0]
        matches=set(re.findall(r'(?<![\w.])([0-9]{1,4}(?:[.,][0-9]+)?\s*(?:mm|cm|m))\b',txt,re.I))
        if len(matches)!=1:return None
        try:return input_fields({key:matches.pop()})[key]
        except ValueError:return None
    def topbox(x0,x1,fit):
        return (x0,max(0,min(np.polyval(fit,x0),np.polyval(fit,x1))-h*.075),x1,max(np.polyval(fit,x0),np.polyval(fit,x1))-h*.005)
    width=read('largura_mm',topbox(xa+la*.12,k-la*.10,l),math.degrees(math.atan(sa)))
    depth=read('profundidade_mm',topbox(k+lb*.07,xb+lb*.06,r),math.degrees(math.atan(sb)))
    height=read('altura_mm',(vxb+1,vya+(vyb-vya)*.24,min(w,vxb+w*.12),vyb-(vyb-vya)*.24),-90)
    out={'largura_mm':width,'profundidade_mm':depth,'altura_mm':height}
    return out if all(out.values()) and .12<depth/width<.85 else {}
