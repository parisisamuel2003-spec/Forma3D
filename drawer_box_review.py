"""Preview a butt-jointed drawer box only after a human reviews the topology.

The raster dimension reader confirms sizes, not joints or bottom elevation.
Axes: X across, Y front to rear, Z upward from the sides' underside.
"""
from math import isfinite
from pathlib import Path

from engine import parse_geometry, skp
from export_files import free_stem, write_new_file

BOTTOM_QUESTION = "Quantos mm a face inferior do fundo fica acima da face inferior das laterais?"


def assemble(evidence, *, topology_confirmed=False, bottom_offset_mm=None):
    if not evidence or topology_confirmed is not True:
        raise ValueError("Confirme na vista laterais inteiras, traseira entre elas e fundo à frente da traseira.")
    w, d, h = evidence["box_mm"]
    side, back, bottom = (evidence[key] for key in ("side_mm", "back_mm", "bottom_mm"))
    t = side[0]
    if (min(w,d,h,*side,*back,*bottom)<=0 or side!=(t,d,h)
            or back!=(w-2*t,t,h) or bottom!=(w-2*t,d-t,t)):
        raise ValueError("Medidas não fecham para a caixa com juntas de topo.")
    if bottom_offset_mm is None:
        return {"questions":[BOTTOM_QUESTION], "pieces":[]}
    if (type(bottom_offset_mm) not in (int,float) or not isfinite(bottom_offset_mm)
            or not 0<=bottom_offset_mm<h-bottom[2]):
        raise ValueError("Altura do fundo fora da caixa.")
    pieces = [{"name":"REVISAO NAO FABRICAR - "+name, "shape":"box",
               "origin_mm":list(origin),"size_mm":list(size)}
              for name,origin,size in (("Lateral esquerda",(0,0,0),side),
                                      ("Lateral direita",(w-t,0,0),side),
                                      ("Traseira",(t,d-t,0),back),
                                      ("Fundo",(t,0,bottom_offset_mm),bottom))]
    return {"unit":"mm", "overall_mm":[w,d,h], "questions":[], "pieces":pieces,
            "warnings":["Somente caixa da gaveta. Altura do fundo confirmada manualmente; sem frente ou ferragens."]}


def save(folder, evidence, **confirmation):
    model = assemble(evidence, **confirmation)
    if model["questions"]:
        raise ValueError(model["questions"][0])
    spec,parts,_,_ = parse_geometry(model)
    folder = Path(folder)
    base = "Forma3D_REVISAO_NAO_FABRICAR_Caixa_gaveta"
    dest = folder/(free_stem(folder,base,[".skp"])+".skp")
    write_new_file(dest, lambda p: skp(spec,parts,p,show_dimensions=False))
    return dest
