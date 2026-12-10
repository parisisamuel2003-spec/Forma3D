"""Check butt-jointed drawer boxes whose floor is attached underneath.

QA accepts explicit inch-label evidence transcribed from a drawing. There is
no OCR, finish-front placement, or assumption about a cabinet/slide datum.
"""
from pathlib import Path

from engine import parse_geometry, skp
from export_files import free_stem, write_new_file
from shelf_chain_assembly_review import inches


def assemble(*, side, ends, floor, box, joints, floor_attachment):
    """Inputs in dimensions X/Y/Z except cuts, which use thickness-first.

    side: thickness/depth/height; ends: thickness/width/height;
    floor: thickness/depth/width; box: width/depth/wall height (no floor).
    """
    if joints != "ends_between_sides" or floor_attachment != "full_face_under":
        raise ValueError("Confirme os dois topos entre laterais e o fundo por baixo.")
    t,len_side,h = map(inches,side)
    t_end,clear,end_h = map(inches,ends)
    ft,fd,fw = map(inches,floor)
    w,d,wall_h = map(inches,box)
    if (w!=2*t+clear or d!=len_side or wall_h!=h or h!=end_h
            or (fw,fd)!=(w,d) or d<=2*t_end or ft>=h):
        raise ValueError("Cotas da lista, figura e posição do fundo não fecham.")
    def mm(values):
        return [float(n*127/5) for n in values]
    pieces = [{"name":"REVISAO NAO FABRICAR - "+name, "shape":"box",
               "origin_mm":mm(origin), "size_mm":mm(size)}
              for name,origin,size in (
                  ("Lateral esquerda",(0,0,ft),(t,d,h)),
                  ("Lateral direita",(w-t,0,ft),(t,d,h)),
                  ("Travessa frontal da caixa",(t,0,ft),(clear,t_end,h)),
                  ("Traseira",(t,d-t_end,ft),(clear,t_end,h)),
                  ("Fundo aplicado",(0,0,0),(fw,fd,ft)))]
    return {"unit":"mm","overall_mm":mm((w,d,h+ft)),"pieces":pieces,
            "questions":[],"warnings":["Caixa da gaveta, sem frente decorativa ou ferragens."]}


def save(folder, **evidence):
    spec,parts,_,_ = parse_geometry(assemble(**evidence))
    folder = Path(folder)
    base = "Forma3D_REVISAO_NAO_FABRICAR_Gaveta_com_fundo_aplicado"
    dest = folder/(free_stem(folder,base,[".skp"])+".skp")
    write_new_file(dest,lambda p: skp(spec,parts,p,show_dimensions=False))
    return dest
