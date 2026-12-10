"""Scoped QA for the published Shaker plan; not a generic import or fabrication route."""
from fractions import Fraction as F
from pathlib import Path
import re

import fitz

from engine import parse_geometry, skp
from export_files import free_stem, write_new_file


def _words(page, box):
    return [w[4] for w in sorted(page.get_text("words", clip=fitz.Rect(box)), key=lambda w: w[0])]


def _cut_row(page, y, name):
    number, *tail = _words(page, (80, y, 325, y+12))
    labels, dims = tail[:-3], tail[-3:]
    if " ".join(labels) != name or int(number) != 2:
        raise ValueError("Linha da lista não confirmada.")
    # This edition separates the integer and fraction in print but joins them in PDF text.
    def inch(token):
        if token.isascii() and token.isdecimal():
            return F(token)
        m = re.fullmatch(r"(\d*?)(\d)⁄(\d)", token)
        if not m:
            raise ValueError("Fração da lista não confirmada.")
        whole, n, d = m.groups()
        if not 0 < int(n) < int(d):
            raise ValueError("Fração inválida.")
        return F(whole or "0") + F(int(n), int(d))
    return tuple(map(inch, dims))


def _profile_sizes(page):
    # Boxes mark explicit dimension labels from the reviewed elevation/profile.
    # Coordinates locate text only; they are never used as measuring scale.
    def one(box, allow_half=False):
        token, = _words(page, box)
        m = re.fullmatch(r'(\d+)(ø?)"', token)
        if not m or (m[2] and not allow_half):
            raise ValueError("Cota do perfil não confirmada.")
        # In this page font, ø renders as the half-inch fraction (visually verified).
        return F(m[1]) + (F(1,2) if m[2] else 0)

    return (one((198,672,226,685)), one((380,505,396,517)),
            one((516,244,537,254)), one((499,254,518,265), True),
            tuple(one((572,y,590,y+11), True) for y in (406,495,588)))


def inspect(doc):
    if doc.needs_pass or len(doc) not in (3,36):
        raise ValueError("Edição do plano não reconhecida.")
    text, cut, graphic = (doc[i] for i in ((0,1,2) if len(doc)==3 else (18,19,20)))
    if any(p.rotation or tuple(p.rect)!=(0,0,648,774) for p in (text,cut,graphic)):
        raise ValueError("Páginas de referência não reconhecidas.")
    if any("Shaker Hanging Cabinet" not in p.get_text() for p in (cut,graphic)):
        raise ValueError("A lista e a vista não são do mesmo móvel.")
    if not {"Plan","Elevation","Profile"} <= set(graphic.get_text().split()):
        raise ValueError("Vistas de referência ausentes.")
    prose = " ".join(text.get_text().split())
    if not re.search(r"front edges of the top, bottom and shelves perfectly flush with the front edge of the side pieces",prose):
        raise ValueError("Alinhamento das frentes não demonstrado.")
    m = re.search(r'The dados for the shelves are ([1-9])⁄([1-9])" deep',prose)
    if not m:
        raise ValueError("Profundidade lateral do encaixe ausente.")
    groove=F(int(m[1]),int(m[2]))
    st, sd, sh = _cut_row(cut,575,"Sides")
    bt, bd, bw = _cut_row(cut,587,"Inside top & bottom")
    pt, pd, pw = _cut_row(cut,599,"Shelves")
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


def save(pdf, folder):
    with fitz.open(pdf) as doc:
        model = inspect(doc)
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
