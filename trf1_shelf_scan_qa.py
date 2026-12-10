"""Read printed gaps and thicknesses from the public TRF1 scan; no CAD."""
import io
import re
import shutil
import subprocess
from pathlib import Path

import fitz
import numpy as np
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


def _ocr(picture,psm,tessdata):
    blob=io.BytesIO()
    ImageOps.expand(picture,border=14,fill=255).save(blob,format="PNG")
    args=["tesseract","stdin","stdout","--psm",str(psm),"-l","eng",
          "-c","tessedit_char_whitelist=.0123456789"]
    if tessdata:
        args+=["--tessdata-dir",str(Path(tessdata))]
    completed=subprocess.run(args,input=blob.getvalue(),capture_output=True,check=True,timeout=10,
                             creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    return completed.stdout.decode().strip()


def _render_label(page, box, zoom):
    pix=page.get_pixmap(matrix=fitz.Matrix(zoom,zoom),clip=fitz.Rect(box),alpha=False)
    return Image.frombytes("RGB",(pix.width,pix.height),pix.samples).convert("L").rotate(-90,expand=True)


def _votes(page,x,y,h,leading_zero_omitted,tessdata):
    tokens=[]
    for zoom in (6,8,10):
        picture=_render_label(page,(x-5,y-h/2,x+5,y+h/2),zoom)
        raw=_ocr(picture,7,tessdata)
        if leading_zero_omitted and re.fullmatch(r"\.?[0-9]{2}",raw):
            tokens.append(int(raw.lstrip("."))*10)
        if not leading_zero_omitted and re.fullmatch(r"[1-9]\.[0-9]{2}",raw):
            tokens.append(int(raw.replace(".",""))*10)
    return tokens[0] if len(tokens)>=2 and len(set(tokens))==1 else None


def _short_value(page,y,tessdata):
    """Trim the thin line tails above the ink-dense digit band, not the glyphs."""
    votes=[]
    for zoom in (10,13,16):
        picture=_render_label(page,(426,y-7,434,y+7),zoom)
        densities=(np.asarray(picture)<140).sum(axis=1)
        if not densities.max():
            continue
        rows=np.flatnonzero(densities>densities.max()*.33)
        first=int(rows[0])
        if not (picture.height*.12<first<picture.height*.65
                and rows[-1]-first>=picture.height*.20):
            continue
        clean=picture.crop((0,first-2,picture.width,picture.height))
        raw_values=[_ocr(clean,psm,tessdata) for psm in (8,13)]
        values=[int(raw.lstrip("."))*10 for raw in raw_values
                if re.fullmatch(r"\.?[0-9]{2}",raw)]
        if len(set(values))>1:
            return None
        if len(values)==2:
            votes.append(values[0])
    return votes[0] if len(votes)>=2 and len(set(votes))==1 and votes[0]>0 else None


def _identify(doc):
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
    return width,depth,height


def inspect(doc, tessdata=None):
    envelope=_identify(doc)
    if not envelope:
        return None
    width,depth,height=envelope
    page=doc[28]
    read={name:_votes(page,x,y,h,omit,tessdata) for name,x,y,h,omit in _LABELS}
    if read["overall_height"]!=height:
        return None
    thickness=[_short_value(page,y,tessdata) for y in _BANDS]
    gaps=[read[key] for key,*_ in _LABELS[:5]]
    remainder=height-sum(gaps) if all(v is not None for v in gaps) else None
    levels=[]
    if (remainder is not None and all(t is not None for t in thickness)
            and min(gaps)>0 and read["side_body_height"] is not None
            and 0<read["side_body_height"]<height
            and sum(thickness)==remainder):
        _top, upper, middle, lower=thickness
        _gap_top, gap_upper, gap_middle, gap_lower, base=gaps
        first=base+gap_lower
        second=first+lower+gap_middle
        levels=[first,second,second+middle+gap_upper]
    return {"outer_mm":(width,depth,height),"visible_labels_mm":read,
            "thin_labels_ocr_mm":thickness,"source_pages":[28,29],
            "unallocated_height_mm":remainder,
            "fixed_shelf_bottoms_mm":levels,
            "technical_export_allowed":False,"pieces":[]}


def entries(doc, page, tessdata):
    """Return an explicit review-only result for this recognized scanned sheet."""
    if page!=28 or not _identify(doc):
        return []
    base={"label":"Estante TRF1 — revisão de cotas", "focus":None, "draft":None,
          "diagnostic":True, "bookcase_unverified":True}
    result=None
    if not shutil.which("tesseract"):
        reason="O leitor de texto do escaneado não está disponível neste ambiente."
    else:
        try:
            result=inspect(doc,tessdata)
            reason="As cotas do escaneado não fecharam com a altura do memorial."
        except (OSError, RuntimeError, subprocess.SubprocessError):
            reason="Não foi possível ler as cotas do escaneado neste ambiente."
    levels=result["fixed_shelf_bottoms_mm"] if result else []
    if not levels:
        if result:
            reason="Os números lidos não confirmam todas as alturas das prateleiras."
        return [{**base,"status":"Escaneado identificado • alturas não confirmadas",
                 "note":reason+" Confira o frontal cotado. Nenhum SKP liberado."}]
    values=", ".join(f"{n:,}".replace(",",".") for n in levels)
    return [{**base, "status":"3 alturas de prateleiras verificadas • sem modelo 3D",
             "note":f"Na vista frontal (pág. 29), as faces inferiores das três prateleiras fixas estão a "
                    f"{values} mm da base externa. "
                    "Para posicionar as peças, falta confirmar largura, profundidade e recuos "
                    "das próprias prateleiras. A prateleira regulável não foi posicionada. Nenhum SKP liberado."}]
