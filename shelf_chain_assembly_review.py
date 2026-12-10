"""Position measured shelves in a body coordinate system for review.

All input labels must be transcribed from corroborated dimensioned views.
This module does not OCR, choose units, infer gaps, or create a complete cabinet.
"""
from fractions import Fraction
from pathlib import Path
import re

from engine import parse_geometry, skp
from export_files import free_stem, write_new_file

_INCH = re.compile(r'(?:(\d{1,3})(?:\s+(\d{1,2})/(\d{1,2}))?|(\d{1,2})/(\d{1,2}))["″]')


def inches(label):
    if not isinstance(label,str) or not (m:=_INCH.fullmatch(label.strip())):
        raise ValueError("Cota deve incluir fração válida e símbolo de polegada.")
    whole,num,den,short_num,short_den = m.groups()
    if not (num or short_num):
        val = Fraction(int(whole))
    else:
        a,b = int(num or short_num),int(den or short_den)
        if b not in (2,4,8,16,32,64) or not 0<a<b:
            raise ValueError("Fração de polegada inválida.")
        val = int(whole or 0)+Fraction(a,b)
    if not 0<val<=180:
        raise ValueError("Cota fora do intervalo de revisão.")
    return val


def _mm(*values):
    return [float(n*Fraction(127,5)) for n in values]


def assemble(*, body, side_thick, clear_width, blanks, lowest_top, lowest_under,
             rises, upper_gap, side_insertion, front_setback, rear_gap, slot_run):
    """Inputs are literal inch labels; 'rises' are clear gaps bottom to top."""
    w,d,h = map(inches,body)
    sw,sd,t = map(inches,blanks)
    side,opening = map(inches,(side_thick,clear_width))
    top,under,head = map(inches,(lowest_top,lowest_under,upper_gap))
    insertion,front,back,run = map(inches,(side_insertion,front_setback,rear_gap,slot_run))
    gaps = tuple(map(inches,rises))
    if not 1<=len(gaps)<=10:
        raise ValueError("Informe a sequência completa de vãos entre prateleiras.")
    if (2*side+opening != w or sw != opening+2*insertion
            or insertion>=side or sd+front+back != d or not 0<run<sd):
        raise ValueError("Cotas em planta não fecham com largura, encaixe ou recuos.")
    if under+t != top or top+sum(g+t for g in gaps)+head != h:
        raise ValueError("Cotas verticais não fecham com as posições ou altura total.")
    notch = sd-run
    outline = [(insertion,0),(sw-insertion,0),(sw-insertion,notch),(sw,notch),
               (sw,sd),(0,sd),(0,notch),(insertion,notch)]
    positions = [under]
    for gap in gaps:
        positions.append(positions[-1]+t+gap)
    parts = [{"name":f"REVISAO NAO FABRICAR - Prateleira {i+1}","shape":"profile",
              "origin_mm":_mm(side-insertion,front,z),"size_mm":_mm(sw,sd,t),
              "profile":{"plane":"xy","points_mm":[_mm(x,y) for x,y in outline]}}
             for i,z in enumerate(positions)]
    return {"unit":"mm","questions":[],"warnings":["Somente prateleiras; não inclui o corpo."],
            "overall_mm":_mm(sw,sd,positions[-1]-under+t),"pieces":parts}


def save(folder, **evidence):
    model = assemble(**evidence)
    spec,parts,_,_ = parse_geometry(model)
    # parse_geometry normalizes the model to its own bbox. Restore the proven
    # offset relative to the shelf-less body (front, left and floor datums).
    for part,piece in zip(parts,model["pieces"]):
        part.xyz = tuple(piece["origin_mm"])
    folder = Path(folder)
    base = "Forma3D_REVISAO_NAO_FABRICAR_Prateleiras_posicionadas"
    dest = folder/(free_stem(folder,base,[".skp"])+".skp")
    write_new_file(dest, lambda p: skp(spec,parts,p,show_dimensions=False,
                                      camera_origin_mm=parts[0].xyz))
    return dest
