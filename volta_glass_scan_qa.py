"""Independent low-resolution scan benchmark. Native summary is not shelf geometry."""
from decimal import Decimal
import re

import fitz
from PIL import Image

from trf1_shelf_scan_qa import _embedded_text, _render_label


_LABELS=((415.1,181.6),(415.1,226.6),(415.1,275.8),(415.1,325),(415.1,366.7),(405.1,276))
_SPEC=re.compile(r"uma estante com frente em laca preta e medidas de "
                 r"(\d+,\d+) x (\d+,\d+) x (\d+,\d+)\s*m, terá "
                 r"(\d+) prateleiras de vidro (\d+)\s*mm")
_CALLOUT=re.compile(r"\bprateleira de [v¥w]idro\s+(\d+)\s*mm\b",re.I)


def _unique(votes):
    return votes[0] if len(votes)>=2 and len(set(votes))==1 else None


def _callout(page,tess):
    votes=[]
    for zoom in (5,8,10):
        pix=page.get_pixmap(clip=fitz.Rect(305,191,382,210),
                            matrix=fitz.Matrix(zoom,zoom),alpha=False)
        image=Image.frombytes("RGB",(pix.width,pix.height),pix.samples).convert("L")
        raw=_embedded_text(image,tess,12)
        if m:=_CALLOUT.search(raw):
            votes.append(int(m[1]))
    return _unique(votes)


def _height_label(page,x,y,tess):
    votes=[]
    for zoom in (8,12,18):
        image=_render_label(page,(x-3.1,y-6,x+3.1,y+6),zoom)
        raw=_embedded_text(image,tess,14)
        # No O→0 replacements or decimal guessing in this low-resolution scan.
        if re.fullmatch(r"\d[,.]\d{2}",raw):
            votes.append(int(Decimal(raw.replace(",","."))*1000))
    return _unique(votes)


def inspect(doc,tessdata):
    if doc.needs_pass or len(doc)!=50:
        return None
    spec,section=doc[1],doc[27]
    text=" ".join(spec.get_text().casefold().split())
    labels=" ".join(section.get_text().casefold().split())
    if ("pregão presencial nº 06/2021" not in labels or "página 28" not in labels
            or "câmara municipal de volta redonda" not in labels or section.rotation):
        return None
    matches=list(_SPEC.finditer(text))
    if len(matches)!=1:
        return None
    w,h,d,n,t=matches[0].groups()
    w,h,d=(int(Decimal(x.replace(",","."))*1000) for x in (w,h,d))
    t=int(t)
    crop_mm=_callout(section,tessdata) if tessdata else None
    thickness=t if crop_mm==t else None
    labels_mm=[_height_label(section,x,y,tessdata) if tessdata else None for x,y in _LABELS]
    return {"outer_mm":(w,d,h),"shelf_count_in_spec":int(n),"shelf_thickness_mm":thickness,
            "ocr_height_labels_mm":labels_mm,"source_pages":[2,28],
            "positions_mm":[],"pieces":[],"technical_export_allowed":False}


def entries(doc,page,tessdata):
    if page!=27:
        return []
    try:
        result=inspect(doc,tessdata)
    except (OSError, ValueError, RuntimeError):
        result=inspect(doc,None)
    if not result:
        return []
    w,d,h=result["outer_mm"]
    count=result["shelf_count_in_spec"]
    thickness=result["shelf_thickness_mm"]
    evidence=f"O memorial (pág. 2) especifica {count} prateleiras e um móvel de {w} × {d} × {h} mm (L × P × A)."
    if thickness:
        evidence+=f" A nota do corte (pág. 28) confirma vidro de {thickness} mm."
    return [{"label":"Estante de vidro — revisão de cotas","diagnostic":True,
             "bookcase_unverified":True,"draft":None,"focus":None,
             "status":"Estante de vidro identificada • posições não confirmadas",
             "note":evidence+" As cotas de nível não puderam ser confirmadas. "
                   "Use um PDF com o corte em melhor resolução e cotas das próprias prateleiras. Nenhum SKP liberado."}]
