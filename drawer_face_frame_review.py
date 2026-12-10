"""Place a four-piece face frame using printed offsets relative to the box."""
from pathlib import Path

from engine import parse_geometry, skp
from export_files import free_stem, write_new_file
from shelf_chain_assembly_review import inches
from underlaid_drawer_review import assemble as assemble_box

_THICKNESS_QUESTION = "Qual é a espessura real das quatro peças da moldura frontal?"


def assemble(*, drawer, stile_width, frame_height, rail_length, rail_height,
             left_overlay, right_overlay, top_overlay, placement, thickness=None):
    """Overlay labels measured from outer sides/top; Y=0 is the box front."""
    if placement != "face_flush_against_box":
        raise ValueError("Confirme que a moldura encosta na frente da caixa.")
    base = assemble_box(**drawer)
    width, depth, wall_height = map(inches,drawer["box"])
    floor_thickness = inches(drawer["floor"][0])
    height = wall_height + floor_thickness
    a,h,r,b = map(inches,(stile_width,frame_height,rail_length,rail_height))
    left,right,top = map(inches,(left_overlay,right_overlay,top_overlay))
    full_w=left+width+right
    z=height+top-h
    # Keep the opening exposed and all four boards touching the box front.
    if (a*2+r!=full_w or 2*b>=h or min(a-left,a-right,b-top,b+z)<=0):
        raise ValueError("Cotas da moldura, avanços ou contatos não fecham.")
    if thickness is None:
        return {"questions":[_THICKNESS_QUESTION],"pieces":[]}
    t=inches(thickness)
    def mm(v):
        return [float(x*127/5) for x in v]
    for name,origin,size in (
        ("Montante esquerdo",(-left,-t,z),(a,t,h)),
        ("Montante direito",(width+right-a,-t,z),(a,t,h)),
        ("Travessa inferior",(a-left,-t,z),(r,t,b)),
        ("Travessa superior",(a-left,-t,z+h-b),(r,t,b)),
    ):
        base["pieces"].append({"name":"REVISAO NAO FABRICAR - "+name,"shape":"box",
                               "origin_mm":mm(origin),"size_mm":mm(size)})
    base["overall_mm"]=mm((full_w,depth+t,height+top-min(0,z)))
    base["warnings"]=["Caixa e moldura de revisão; sem ferragens ou posicionamento dentro do móvel."]
    return base


def save(folder, **evidence):
    model=assemble(**evidence)
    if model["questions"]:
        raise ValueError(model["questions"][0])
    spec,parts,_,_=parse_geometry(model)
    folder=Path(folder)
    base="Forma3D_REVISAO_NAO_FABRICAR_Gaveta_emoldurada"
    dest=folder/(free_stem(folder,base,[".skp"])+".skp")
    write_new_file(dest,lambda p: skp(spec,parts,p,show_dimensions=False))
    return dest
