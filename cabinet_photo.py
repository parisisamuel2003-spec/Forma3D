"""Read a bounded kind of isolated, dimensioned cabinet render."""
import re
from PIL import Image
from cabinet import input_fields

DIMENSION=re.compile(r'(?<![\w.])([0-9]{1,4}(?:[.,][0-9]+)?\s*(?:mm|cm|m))\b',re.I)

def read_dimensioned_cabinet(im,ocr):
    import numpy as np
    work=im.convert('RGB')
    work.thumbnail((1400,1400))
    w,h=work.size
    if w<550 or h<310: return None
    a=np.asarray(work,dtype=np.int16)
    dense=(a.min(axis=2)<228)
    rows=np.flatnonzero(dense.sum(axis=1)>w*.38)
    if len(rows)<h*.42:return None
    y0,y1=int(rows[0]),int(rows[-1])
    # Reject scenes, border-touching objects and multiple product images.
    if len(rows)<(y1-y0+1)*.93 or not (.025*h<y0 and .06*h<h-y1<.4*h): return None
    col_counts=dense[y0:y1].sum(axis=0)
    filled=col_counts>(y1-y0)*.47
    cols=np.flatnonzero(np.convolve(filled.astype('i2'),np.ones(9,dtype='i2'),mode='same')>=6)
    groups=np.split(cols,np.flatnonzero(np.diff(cols)>6)+1)
    cols=max(groups,key=len)
    if len(cols)<w*.55: return None
    x0,x1=int(cols[0]),int(cols[-1])
    ow,oh=x1-x0,y1-y0
    if not (.07*w<x0 and x1<.96*w and ow/oh>1.16):return None
    wood=(a[:,:,0]-a[:,:,2]>32)&(a[:,:,0]-a[:,:,1]>11)&(a[:,:,1]-a[:,:,2]>8)
    wood_side=np.flatnonzero(wood[y0+oh//4:y0+oh//2,x0:x0+ow//4].mean(axis=0)>.55)
    if len(wood_side)<ow*.04 or len(wood_side)>ow*.23:return None
    front=x0+int(wood_side[-1])+1
    if front-x0>ow*.24 or wood_side[0]>ow*.03:return None
    # Figure's front is light neutral. Brown regions near its bottom are handles,
    # not generic handles on an arbitrary photo. Only count strong separate runs.
    mid=a[y0+oh//3:y0+oh//2,front+12:x1-8]
    if not mid.size or np.mean((mid.max(axis=2)-mid.min(axis=2)<24)&(mid.min(axis=2)>115))<.84:return None
    handle=wood[y0+int(oh*.77):y0+int(oh*.965),front+5:x1-6]
    ys=np.flatnonzero(handle.sum(axis=1)>(x1-front)*.22)
    if not len(ys):return None
    handle=handle[max(0,int(ys[0])-2):int(ys[-1])+3]
    if not len(handle) or len(handle)>oh*.10:return None
    xs=np.flatnonzero(handle.sum(axis=0)>max(3,int(len(handle)*.32)))
    regions=[g for g in np.split(xs,np.flatnonzero(np.diff(xs)>3)+1) if len(g)>(x1-front)*.08]
    if not 2<=len(regions)<=5:return None
    centers=np.array([g.mean()/(x1-front) for g in regions])
    if max(abs(c-(i+.5)/len(regions)) for i,c in enumerate(centers))>.09:return None

    def read(key,box):
        c=work.crop(tuple(round(x) for x in box)).convert('L')
        # Light background stays white and fine dimension arrow strokes don't
        # cross into the dark glyphs when a magnified crop is passed to OCR.
        out=ocr(c.convert('RGB')).split('\nPosições',1)[0]
        hits={re.sub(r'\s+','',m) for m in DIMENSION.findall(out)}
        if len(hits)!=1:return None
        try:return input_fields({key:hits.pop()})[key]
        except ValueError:return None
    # The shorter bottom-left rail belongs to the receding side. The bottom
    # span of the façade belongs to width, and the separate left label to height.
    values={
      'altura_mm':read('altura_mm',(0,y0+oh*.19,x0-6,y0+oh*.82)),
      'largura_mm':read('largura_mm',(front+ow*.22,y1+5,min(w,front+ow*.65),h)),
      'profundidade_mm':read('profundidade_mm',(max(0,x0-ow*.10),y1+5,front+ow*.06,h)),
    }
    if not all(values.values()):return None
    width,depth,height=(values[k] for k in ('largura_mm','profundidade_mm','altura_mm'))
    if not (.14<depth/width<.55 and 1.12<width/height<4.0):return None
    if not .65<(x1-front)/oh/(width/height)<1.38:return None
    return {**values,'portas':len(regions)}
