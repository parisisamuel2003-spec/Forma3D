"""Experimental evidence candidate: never confirms a measure or exports CAD."""
import re
from dataclasses import dataclass

from PIL import Image, ImageFilter, ImageOps

ROW = re.compile(r'^\s*(\d{1,4})\s*,\s*(\d{1,4})\s*:\s*(\d{2,5}(?:[.,]\d{1,3})?)\s*$')

@dataclass(frozen=True)
class Token:
    text: str
    x: float
    y: float

def mapped_tokens(text):
    """Inverse of a 90-degree clockwise rotation, on normalized coordinates."""
    for line in text.splitlines():
        found = ROW.fullmatch(line)
        if not found:
            continue
        x, y, number = found.groups()
        if 0 < int(x) < 1000 and 0 < int(y) < 1000:
            yield Token(number.replace(',', '.'), int(y)/1000, 1-int(x)/1000)

def dark_columns(img, t):
    # Position is taken from the OCR pass, not from the drawing's test answer.
    gray = ImageOps.grayscale(img)
    gray.thumbnail((1300,1300))
    w,h = gray.size
    pix = gray.load()
    tx,ty = round(t.x*w),round(t.y*h)
    if w<450 or h<300 or not 0<ty<h:
        return []
    hits=[]
    dark=lambda x,y:pix[x,y]<140
    for x in range(max(1,tx+round(.006*w)), min(w-2,tx+round(.065*w))):
        if not dark(x,ty):
            continue
        lo=hi=ty
        while lo>0 and dark(x,lo-1):
            lo-=1
        while hi<h-1 and dark(x,hi+1):
            hi+=1
        if hi-lo<.18*h or not lo+.18*(hi-lo)<=ty<=hi-.18*(hi-lo):
            continue
        # Require a horizontal connector near both ends, on the same side of the rail.
        length=round(.03*w)
        radius=max(3,round(.012*h))
        if x+length>=w:
            continue
        def cross(y):
            return any(sum(dark(u,v) for u in range(x+2,x+length+1))>=.8*(length-1)
                       for v in range(max(0,y-radius),min(h,y+radius+1)))
        if cross(lo) and cross(hi):
            if hits and x-hits[-1][-1]<=2:
                hits[-1].append(x)
            else:
                hits.append([x])
    return [sum(xs)/len(xs)/w for xs in hits]

def candidates(image, ocr):
    rotated = image.transpose(Image.Transpose.ROTATE_270)
    other = rotated.convert('L').filter(ImageFilter.UnsharpMask(radius=1.2,percent=115,threshold=2))
    first=list(mapped_tokens(ocr(rotated,language='por+eng')))
    second=list(mapped_tokens(ocr(other,language='por+eng')))
    result=[]
    for a in first:
        near=[b for b in second if abs(a.x-b.x)<.012 and abs(a.y-b.y)<.018]
        if len(near)!=1 or a.text!=near[0].text:
            continue
        same=[c for c in first if abs(a.x-c.x)<.012 and abs(a.y-c.y)<.018]
        if len(same)!=1:
            continue
        rails=dark_columns(image,a)
        if len(rails)==1:
            result.append(a)
    return tuple(result)
