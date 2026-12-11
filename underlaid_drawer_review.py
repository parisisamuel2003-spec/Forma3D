"""Check butt-jointed drawer boxes whose floor is attached underneath.

QA accepts explicit inch-label evidence transcribed from a drawing. There is
no OCR, finish-front placement, or assumption about a cabinet/slide datum.
"""
from fractions import Fraction
from pathlib import Path
import re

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


def _positive_mm(number):
    try:
        value=str(number)
        if not re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,6})?",value):
            raise ValueError
        q=Fraction(value)
        if not 0<q<=3000:
            raise ValueError
        return q
    except (ValueError,TypeError,OverflowError,ZeroDivisionError):
        raise ValueError("Informe uma cota positiva em milímetros, até 3.000 mm.") from None


def assemble_rabbeted(*, side, ends, floor, box_width, rabbet, topology,
                      face=None, face_overhang=None, face_alignment=None):
    """A measured drawer, with two full-height inside end rabbets per side.

    Inputs are thickness × width × length (mm), from a checked stock list.
    The separate confirmations define the only supported joint/floor variant.
    """
    if topology!="paired_inside_end_rabbets_full_height_and_flush_underlay":
        raise ValueError("Confirme os rebaixos passantes para dentro nos quatro encontros e o fundo inteiro aplicado por baixo, rente à caixa.")
    t,h,d=map(_positive_mm,side)
    end_t,end_h,end_w=map(_positive_mm,ends)
    ft,fd,fw=map(_positive_mm,floor)
    w=_positive_mm(box_width)
    g,run=map(_positive_mm,rabbet)
    if (not 0<g<t or run!=end_t or 2*run>=d or h!=end_h or ft>=h
            or w!=end_w+2*(t-g) or (fw,fd)!=(w,d)):
        raise ValueError("Cotas não fecham: confira largura, comprimento do rebaixo e fundo rente às quatro bordas.")
    x=y=z=0
    far=(w,d,ft+h)
    if face is not None:
        if face_alignment!="centered_against_box_front" or face_overhang is None:
            raise ValueError("Confirme a face centralizada e encostada na frente da caixa e a sobra abaixo da face inferior do fundo.")
        y,fh,fw=map(_positive_mm,face)
        z=_positive_mm(face_overhang)
        if fw<w or z+ft+h>fh:
            raise ValueError("Cotas da face decorativa não cobrem a caixa na posição confirmada.")
        x=(fw-w)/2
        far=(fw,y+d,fh)
    elif face_overhang is not None or face_alignment is not None:
        raise ValueError("Informe as cotas da face decorativa para posicioná-la.")

    def mm(values): return list(map(float,values))
    def piece(name,pos,size,outline=None):
        p=dict(name="REVISAO NAO FABRICAR - "+name,shape="profile" if outline else "box",
               origin_mm=mm(pos),size_mm=mm(size))
        if outline:
            p["profile"]=dict(plane="xy",points_mm=[mm(pt) for pt in outline])
        return p
    lip=t-g
    left=[(0,0),(lip,0),(lip,run),(t,run),(t,d-run),(lip,d-run),(lip,d),(0,d)]
    right=[(t-a,b) for a,b in reversed(left)]
    items=[
        piece("Lateral esquerda",(x,y,z+ft),(t,d,h),left),
        piece("Lateral direita",(x+w-t,y,z+ft),(t,d,h),right),
        piece("Travessa frontal da caixa",(x+lip,y,z+ft),(end_w,end_t,h)),
        piece("Traseira",(x+lip,y+d-end_t,z+ft),(end_w,end_t,h)),
        piece("Fundo aplicado",(x,y,z),(w,d,ft)),
    ]
    if face is not None: items.append(piece("Frente decorativa",(0,0,0),(far[0],y,far[2])))
    warnings=["Gaveta para revisão, sem raios, furação, puxador, corrediças ou corpo do móvel."]
    if face is None: warnings.append("Frente decorativa não posicionada.")
    return dict(unit="mm",overall_mm=mm(far),pieces=items,questions=[],warnings=warnings,
                review_only=True,technical_export_allowed=False)


def write_rabbeted_review(folder, model):
    if model.get("review_only") is not True or model.get("technical_export_allowed") is not False:
        raise ValueError("Somente a prévia de revisão pode ser exportada por este caminho.")
    spec,parts,_,_=parse_geometry(model)
    folder=Path(folder)
    base="Forma3D_REVISAO_NAO_FABRICAR_Gaveta_rebaixada"
    dest=folder/(free_stem(folder,base,[".skp"])+".skp")
    write_new_file(dest,lambda p:skp(spec,parts,p,show_dimensions=False))
    return dest


def draft_from_stock(stock, depth_mm, face_overhang_mm=None, *, topology_confirmed=False, detail=None):
    if topology_confirmed is not True:
        raise ValueError("Sem confirmação dos encaixes e do fundo, mantenha somente a lista de peças.")
    # The confirmed full-face underlay establishes the overall width. The
    # confirmed through rebate receives the complete thickness of each end.
    def locale(value):
        return value.replace(",",".").strip() if isinstance(value,str) else value
    face={"face":stock["face"], "face_overhang":locale(face_overhang_mm),
          "face_alignment":"centered_against_box_front"} if face_overhang_mm else {}
    result=assemble_rabbeted(side=stock["side"],ends=stock["ends"],
        floor=stock["floor"],box_width=stock["floor"][2],
        rabbet=(locale(depth_mm),stock["ends"][0]),**face,
        topology="paired_inside_end_rabbets_full_height_and_flush_underlay")
    entered=_positive_mm(locale(depth_mm))
    trace=dict(format="drawer_rabbet_review_v1", depth_mm=float(entered),
               depth_origin="user_confirmation", topology_confirmed=True)
    if (detail and detail.get("source")=="native_drawer_side_top_view"
            and entered==_positive_mm(detail["depth_mm"])):
        trace.update(depth_origin="confirmed_pdf_detail",page=detail["page"],
                     side_number=detail["side_number"])
    if face:
        trace["face_overhang_mm"]=float(_positive_mm(face["face_overhang"]))
    result["drawer_trace"]=trace
    return dict(kind="measured_parts",model=result)
