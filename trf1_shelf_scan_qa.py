"""Read selected printed gaps of a public TRF1 scan; never infer shelf thickness."""
import io
import re
import subprocess
from pathlib import Path

import fitz
from PIL import Image, ImageOps

# Manually identified windows of the published scan, not calibration points.
# Coordinates locate labels only. No pixel distances become dimensions.
_LABELS = (
    ("upper_clear", 429, 176, 12, True),
    ("middle_upper_clear", 429, 202, 12, True),
    ("middle_lower_clear", 429, 226, 12, True),
    ("lower_clear", 429, 256, 12, True),
    ("lower_cabinet_height", 429, 306, 12, True),
    ("overall_height", 333, 250, 18, False),
    ("side_body_height", 227, 249, 18, False),
)
_BANDS = (163,189,214,239)


def _votes(page,x,y,h,leading_zero_omitted,tessdata):
    tokens=[]
    for zoom in (6,8,10):
        pix=page.get_pixmap(matrix=fitz.Matrix(zoom,zoom),
                            clip=fitz.Rect(x-5,y-h/2,x+5,y+h/2),alpha=False)
        picture=Image.frombytes("RGB",(pix.width,pix.height),pix.samples)
        picture=ImageOps.expand(picture.convert("L").rotate(-90,expand=True),border=14,fill=255)
        blob=io.BytesIO()
        picture.save(blob,format="PNG")
        args=["tesseract","stdin","stdout","--psm","7","-l","eng",
              "-c","tessedit_char_whitelist=.0123456789"]
        if tessdata:
            args+=["--tessdata-dir",str(Path(tessdata))]
        completed=subprocess.run(args,input=blob.getvalue(),capture_output=True,check=True,timeout=10)
        raw=completed.stdout.decode().strip()
        if leading_zero_omitted and re.fullmatch(r"\.?[0-9]{2}",raw):
            tokens.append(int(raw.lstrip("."))*10)
        if not leading_zero_omitted and re.fullmatch(r"[1-9]\.[0-9]{2}",raw):
            tokens.append(int(raw.replace(".",""))*10)
    return tokens[0] if len(tokens)>=2 and len(set(tokens))==1 else None


def inspect(doc, tessdata=None):
    if doc.needs_pass or len(doc)!=30:
        return None
    spec,page=doc[27],doc[28]
    text=" ".join(spec.get_text().casefold().split())
    dimensions=re.search(r"medindo (\d+) x (\d+) x (\d+) cm \(larg\. x alt\. x prof\.\)",text)
    if not (dimensions and "item 1 - estante – br0020591" in text
            and "03 prateleiras fixas" in text and "prateleira inferior regulável" in text
            and "desenho" in page.get_text().casefold() and not page.rotation and tuple(page.rect)==(0,0,595,842)):
        return None
    width,height,depth=[int(v)*10 for v in dimensions.groups()]
    read={name:_votes(page,x,y,h,omit,tessdata) for name,x,y,h,omit in _LABELS}
    if read["overall_height"]!=height:
        return None
    thickness=[_votes(page,429,y,9,True,tessdata) for y in _BANDS]
    gaps=[read[key] for key,*_ in _LABELS[:5]]
    return {"outer_mm":(width,depth,height),"visible_labels_mm":read,
            "thin_labels_ocr_mm":thickness,"source_pages":[28,29],
            "unallocated_height_mm":height-sum(gaps) if all(v is not None for v in gaps) else None,
            "technical_export_allowed":False,"pieces":[]}
