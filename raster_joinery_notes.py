"""Read explicitly printed joinery callouts from a raster side view.

A review diagnostic: does not estimate by scale, locate pieces, or export.
"""
from collections import Counter
import io
import re
import subprocess

import fitz
from PIL import Image, ImageOps

from shelf_chain_assembly_review import inches

_SIZE = r'(?:\d{1,3}\s+)?\d{1,2}/\d{1,2}\s*["″]'
_PATTERN = {
    "dado": re.compile(rf'^[^0-9/"″]{{0,14}}({_SIZE})\s*D\s*x\s*({_SIZE})\s*W\s*x\s*({_SIZE})\s*L\s+DADOS?\b', re.I),
    "front_setback": re.compile(rf'\bFRONT EDGE OF SHELVES SETBACK\s*({_SIZE})\s*$', re.I),
    "back_rabbet": re.compile(rf'^[^0-9/"″]{{0,14}}({_SIZE})\s*x\s*({_SIZE})\s+RABBET FOR BACK\b', re.I),
}


def _tokens(text,name):
    vals = set()
    for line in text.splitlines():
        for m in _PATTERN[name].finditer(line):
            labels = tuple(" ".join(v.replace("″",'"').split()).replace(' "','"') for v in m.groups())
            try:
                vals.add(tuple(inches(v) for v in labels))
            except ValueError:
                pass
    return vals


def consensus(transcriptions):
    """Require agreement independently for each callout; do not fix OCR digits."""
    side = [s for s in transcriptions if any(re.fullmatch(r"\s*SIDE\s+VIEW\s*",line,re.I)
                                              for line in s.splitlines())]
    if len(side)<2:
        return {}
    answer = {}
    for name in _PATTERN:
        votes = Counter(v for s in side for v in _tokens(s,name))
        if len(votes)==1:
            values,n = next(iter(votes.items()))
            if n>=2:
                answer[name] = values
    return answer


def _images(page):
    pix = page.get_pixmap(matrix=fitz.Matrix(2.4,2.4), colorspace=fitz.csGRAY, alpha=False)
    pic = Image.frombytes("L",(pix.width,pix.height),pix.samples)
    box = pic.point(lambda v: 255 if v < 232 else 0).getbbox()
    if not box:
        return
    pic = pic.crop(box)
    if min(pic.size)<45:
        return
    for factor in (.72,1.02,1.28,1.55):
        im = pic.resize((round(pic.width*factor),round(pic.height*factor)),Image.Resampling.LANCZOS)
        yield ImageOps.expand(im,12,255)


def read(page, tessdata=None, *, command="tesseract"):
    if page.rotation not in (0,90,180,270) or page.get_text().strip() or not page.get_image_info():
        return {}
    if max(page.rect.width,page.rect.height)>1600:
        return {}
    args = [command,"stdin","stdout","--psm","11","-l","eng"]
    if tessdata is not None:
        args.extend(("--tessdata-dir",str(tessdata)))
    scans = []
    try:
        for variant in _images(page):
            b = io.BytesIO()
            variant.save(b,format="PNG")
            p = subprocess.run(args,input=b.getvalue(),capture_output=True,timeout=12,check=True)
            scans.append(p.stdout.decode("utf-8"))
    except (OSError,subprocess.SubprocessError,UnicodeError):
        return {}
    return consensus(scans)

def assembly_labels(notes, shelf_thickness):
    """Return only measurements whose function is explicit in the side callouts."""
    if set(notes) != set(_PATTERN):
        return {}
    insertion,slot_width,run = notes["dado"]
    front, = notes["front_setback"]
    # A rabbet's two dimensions are not proof of which is along the depth
    # axis unless they agree (square rabbet). The assembly still checks closure.
    a,b = notes["back_rabbet"]
    if slot_width != inches(shelf_thickness) or a != b:
        return {}

    def label(val):
        whole,rem = divmod(val,1)
        literal = " ".join(s for s in (str(whole) if whole else "", str(rem) if rem else "") if s)
        return literal+'"'

    return {key:label(val) for key,val in zip(
        ("side_insertion","front_setback","rear_gap","slot_run"),(insertion,front,a,run))}
