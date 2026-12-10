"""Scoped QA for the published Shaker plan; not a generic import or fabrication route."""
from fractions import Fraction as F
from pathlib import Path
import re

import fitz

from engine import parse_geometry, skp
from export_files import free_stem, write_new_file


def _spans(page, font):
    flags = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
    return [(span["text"].strip(),fitz.Rect(span["bbox"]),span["size"])
            for block in page.get_text("dict",flags=flags)["blocks"]
            for line in block.get("lines",[])
            for span in line["spans"] if span["font"]==font]


def _cut_page_rows(page):
    headers = _spans(page,"StoneSans-Semibold")
    cells = _spans(page,"StoneSans")
    def header(label):
        (match,) = (r for t,r,_ in headers if t==label)
        return match
    units, qty = header("SIZES (INCHES)"), header("NO.")
    material = header("MATERIAL")
    cols = [header(name) for name in ("T","W","L")]
    mids = [r.x0+r.width/2 for r in cols]
    if not (qty.x1<mids[0]<mids[1]<mids[2]<material.x0 and
            all(c.y0>units.y0 for c in cols)):
        raise ValueError("Cabeçalhos da lista não confirmados.")
    cuts = [(mids[0]+mids[1])/2,(mids[1]+mids[2])/2]
    bounds = [mids[0]-(cuts[0]-mids[0]),*cuts,mids[2]+(mids[2]-cuts[1])]

    def inch(token):
        if token.isascii() and token.isdecimal():
            return F(token)
        m = re.fullmatch(r"(\d*?)(\d)⁄(\d)",token)
        if not m:
            raise ValueError("Fração da lista não confirmada.")
        whole,n,d = m.groups()
        if not 0<int(n)<int(d):
            raise ValueError("Fração inválida.")
        return F(whole or "0")+F(int(n),int(d))

    result = []
    for label in ("Sides","Inside top & bottom","Shelves"):
        (row,size), = ((r,sz) for t,r,sz in cells if t==label and r.y0>cols[0].y1)
        line = sorted(((r.x0+r.width/2,t) for t,r,_ in cells if abs(r.y0-row.y0)<size*.30))
        count, = (t for x,t in line if qty.x0<=x<=qty.x1)
        if count!="2" or not row.x1<bounds[0]:
            raise ValueError("Linha da lista não confirmada.")
        result.append(tuple(inch("".join(t for x,t in line if lo<=x<hi))
                            for lo,hi in zip(bounds,bounds[1:])))
    return result


def _profile_sizes(page):
    spans = _spans(page,"Matthand")
    images = [fitz.Rect(info["bbox"]) for info in page.get_image_info()]
    def view(label):
        (r,) = (r for t,r,_ in spans if t==label)
        mid = r.x0+r.width/2
        # Attach a view label to its own drawing, not to absolute page coordinates.
        (img,) = (im for im in images if im.x0<mid<im.x1 and
                  -.025<(r.y0-im.y1)/im.height<.065 and im.height>im.width)
        return img
    profile,elevation = view("Profile"),view("Elevation")
    if profile.x0<elevation.x1:
        raise ValueError("Perfil e elevação sobrepostos.")
    def labels(img, xr, yr, half=False):
        results=[]
        for t,r,_ in spans:
            x,y=((r.x0+r.width/2-img.x0)/img.width,(r.y0+r.height/2-img.y0)/img.height)
            m=re.fullmatch(r'(\d+)(ø?)"',t)
            if m and (half or not m[2]) and xr[0]<x<xr[1] and yr[0]<y<yr[1]:
                # Meaning of the legacy glyph is scoped to this reviewed font/layout.
                value=F(m[1])+(F(1,2) if m[2] else 0)
                results.append((y,x,value))
        return sorted(results)
    top,inner = labels(profile,(.2,.8),(0,.12),True)
    gaps = labels(profile,(.80,1),(.34,.86),True)
    if len(gaps)!=3 or max(t[1] for t in gaps)-min(t[1] for t in gaps)>.015:
        raise ValueError("Cadeia de cotas verticais não confirmada.")
    body,trim = labels(elevation,(.2,.8),(.93,1))
    (height,) = labels(elevation,(.93,1),(.32,.84))
    if not (top[2]>inner[2] and trim[2]>body[2]):
        raise ValueError("Cotas de corpo e acabamento não confirmadas.")
    return body[2],height[2],top[2],inner[2],tuple(g[2] for g in gaps)


def inspect(doc):
    if doc.needs_pass or not 3<=len(doc)<=50:
        raise ValueError("Edição do plano não reconhecida.")
    pages = [(p.number,p.get_text()) for p in doc]
    (start,) = (i for i in range(len(doc)-2)
                if "Making a Strong Case" in pages[i][1]
                and all("Shaker Hanging Cabinet" in pages[j][1] for j in (i+1,i+2))
                and "SIZES (INCHES)" in pages[i+1][1]
                and {"Plan","Elevation","Profile"}<=set(pages[i+2][1].split()))
    text,cut,graphic = (doc[i] for i in (start,start+1,start+2))
    if any(p.rotation for p in (text,cut,graphic)):
        raise ValueError("Páginas de referência não reconhecidas.")
    prose = " ".join(text.get_text().split())
    if not re.search(r"front edges of the top, bottom and shelves perfectly flush with the front edge of the side pieces",prose):
        raise ValueError("Alinhamento das frentes não demonstrado.")
    m = re.search(r'The dados for the shelves are ([1-9])⁄([1-9])" deep',prose)
    if not m:
        raise ValueError("Profundidade lateral do encaixe ausente.")
    groove=F(int(m[1]),int(m[2]))
    (st,sd,sh),(bt,bd,bw),(pt,pd,pw) = _cut_page_rows(cut)
    w, h, d, inner_d, gaps = _profile_sizes(graphic)
    if not (0<groove<st and pw==bw==w-2*(st-groove) and sh==h
            and pd==bd==inner_d<sd==d and min(gaps)>0 and sum(gaps)+2*pt+2*bt==h):
        raise ValueError("Lista, encaixe e cadeia vertical não fecham.")
    def mm(values):
        return [float(n*F(127,5)) for n in values]
    levels = (bt+gaps[2], bt+gaps[2]+pt+gaps[1])
    return {"unit":"mm","cabinet_carcass_mm":mm((w,d,h)),
            "overall_mm":mm((pw,pd,levels[1]-levels[0]+pt)),
            "questions":[],"warnings":["Somente prateleiras, sem ferragens ou usinagem."],
            "technical_export_allowed":False,"source_pages":[p.number+1 for p in (text,cut,graphic)],
            "pieces":[{"name":f"REVISAO NAO FABRICAR - Prateleira {i}", "shape":"box",
                       "origin_mm":mm((st-groove,0,z)), "size_mm":mm((pw,pd,pt))}
                      for i,z in enumerate(levels,1)]}


def entries(doc, page_text):
    """Use only an explicitly selected page titled for this cabinet."""
    if "shaker hanging cabinet" not in " ".join(page_text.casefold().split()):
        return []
    entry = {"label":"Armário Shaker — prateleiras", "focus":None,
             "diagnostic":True, "draft":None}
    try:
        model = inspect(doc)
    except (ValueError, RuntimeError):
        return [{**entry,"bookcase_unverified":True,
                 "status":"Armário identificado • posições não confirmadas",
                 "note":"Importe a lista, o perfil cotado e as instruções de montagem no mesmo PDF. "
                        "Se as cotas divergirem, confira o original. Nenhum SKP liberado."}]
    pages = ", ".join(map(str,model["source_pages"]))
    return [{**entry,"shaker_shelf_review":model,"draft":{"kind":"partial","model":model},
             "status":"2 prateleiras posicionadas • revisão",
             "note":f"Cotas nas páginas {pages}. A origem corresponde à base da caixa. "
                    "O modelo não inclui o restante do armário e não serve para fabricação."}]


def save(pdf, folder):
    with fitz.open(pdf) as doc:
        model = inspect(doc)
    return save_model(model,folder)


def save_model(model, folder):
    if (model.get("technical_export_allowed") is not False
            or len(model.get("source_pages",[]))!=3
            or len(model.get("pieces",[]))!=2):
        raise ValueError("Prateleiras não confirmadas para revisão.")
    spec,parts,questions,_ = parse_geometry(model)
    if questions or len(parts)!=2:
        raise ValueError("Prateleiras não confirmadas.")
    for part,row in zip(parts,model["pieces"],strict=True):
        part.xyz=tuple(row["origin_mm"])
    folder=Path(folder)
    stem=free_stem(folder,"Forma3D_REVISAO_NAO_FABRICAR_Shaker_prateleiras",[".skp"])
    path=folder/(stem+".skp")
    write_new_file(path,lambda target: skp(spec,parts,target,camera_origin_mm=(0,0,0),show_dimensions=False))
    return path
