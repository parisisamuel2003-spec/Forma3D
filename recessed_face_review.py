"""Make a review-only framed panel with full-width horizontal rails.

Dimensions are exact literal inch labels checked against separately printed
overall dims and recess, not guessed from photographs. No cabinet placement.
"""
from pathlib import Path

from engine import parse_geometry, skp
from export_files import free_stem, write_new_file
from shelf_chain_assembly_review import inches


def assemble(*, overall, rail, stile, panel, recess, topology, back_flush):
    # All physical dimensions use axis order x,y,z (width,depth,height).
    if topology != "full_width_rails" or back_flush is not True:
        raise ValueError("Confirme as travessas inteiras e o painel rente atrás.")
    w,t,h=map(inches,overall)
    rw,rt,rh=map(inches,rail)
    sw,st,sh=map(inches,stile)
    pw,pt,ph=map(inches,panel)
    offset=inches(recess)
    if not (w==rw==pw+2*sw and t==rt==st==pt+offset and h==2*rh+sh and ph==sh):
        raise ValueError("As cotas do painel, moldura e recuo não fecham.")
    def mm(vals):
        return [float(n*127/5) for n in vals]
    return {"unit":"mm","overall_mm":mm((w,t,h)),"questions":[],
            "warnings":["Somente frente de revisão, sem instalação, usinagem ou ferragens."],
            "pieces":[{"name":"REVISAO NAO FABRICAR - "+label,"shape":"box",
                       "origin_mm":mm(origin),"size_mm":mm(size)}
                      for label,origin,size in (
                          ("Travessa inferior",(0,0,0),(rw,rt,rh)),
                          ("Travessa superior",(0,0,h-rh),(rw,rt,rh)),
                          ("Montante esquerdo",(0,0,rh),(sw,st,sh)),
                          ("Montante direito",(w-sw,0,rh),(sw,st,sh)),
                          ("Painel central recuado",(sw,offset,rh),(pw,pt,ph)))]}


def save(folder, **evidence):
    spec,parts,_,_=parse_geometry(assemble(**evidence))
    folder=Path(folder)
    base="Forma3D_REVISAO_NAO_FABRICAR_Frente_painel_recuado"
    target=folder/(free_stem(folder,base,[".skp"])+".skp")
    write_new_file(target,lambda p:skp(spec,parts,p,show_dimensions=False))
    return target
