"""Use metric dimensions from the public uCAD cut sheet; distinguish cut and placement."""
import re
from fractions import Fraction
from pathlib import Path

from engine import parse_geometry, skp
from export_files import free_stem, write_new_file

from pine_bookcase_review import _inch

_SOURCE="ucad.app/plans/bookshelf/"
_ROLES={"A":("back",1),"B":("side",2),"C":("top / bottom / shelf",6),"D":("kick",1)}
_DIM=re.compile(r'(\d+) mm (\d+(?: \d+/\d+)?|\d+/\d+)"')


def _text(page):
    return " ".join(page.get_text().casefold().split())


def _rows(page):
    result={}
    for block in page.get_text("blocks"):
        fields=block[4].strip().splitlines()
        if not fields or fields[0] not in _ROLES:
            continue
        code=fields[0]
        if len(fields)!=6 or code in result or not fields[2].isdecimal():
            return None
        label,qty=fields[1],int(fields[2])
        if (label,qty)!=_ROLES[code]:
            return None
        dims=[]
        for f in fields[3:]:
            m=_DIM.fullmatch(f)
            if not m:
                return None
            mm=int(m[1])
            inch=_inch(m[2].replace(" ","-"))
            # Inch labels in this source are rounded to 1/16 in.
            if mm<=0 or abs(Fraction(mm)-inch*Fraction(127,5))>Fraction(127,160):
                return None
            dims.append(mm)
        result[code]={"quantity":qty,"size_mm":tuple(dims)}
    return result if set(result)==set(_ROLES) else None


def inspect(doc):
    if doc.needs_pass or len(doc)!=5 or any(p.rotation for p in doc):
        return None
    cover,table,montage=(doc[i] for i in (0,1,3))
    a,b,c=map(_text,(cover,table,montage))
    if not (all(_SOURCE in x for x in (a,b,c)) and "bookshelf plans" in a
            and "part qty length width thickness" in b and "build it step by step" in c):
        return None
    body=re.search(r"shown: bookshelf (\d+) x (\d+) mm",a)
    deep=re.search(r"depth: \d+ to \d+ mm \((\d+) in the cut list",a)
    if not (body and deep):
        return None
    w,h=map(int,body.groups())
    d=int(deep[1])
    try:
        parts=_rows(table)
    except (ValueError,ZeroDivisionError):
        return None
    if not parts:
        return None
    (ah,aw,at),(bh,bd,bt),(cw,cd,ct),(dw,dh,dt)=(parts[k]["size_mm"] for k in "ABCD")
    if not (w==aw==cw+2*bt and h==bh and d==bd+at and bd==cd and dw==cw and ct==dt==bt
            and 0<dh<ah<h and ah+dh==h
            and "the top, the bottom and the shelves between the sides" in c
            and "back over the back edges" in c):
        return None
    return {"overall_mm":(w,d,h),"cut_rows":parts,"source_pages":(1,2,4),
            "horizontal_shelf_start_mm":bt,"shelf_positions_mm":[],
            "technical_export_allowed":False,"pieces":[]}


def entries(doc,page):
    if page not in (0,1) or doc.needs_pass or len(doc)!=5:
        return []
    cover=_text(doc[0])
    if not (_SOURCE in cover and "bookshelf plans" in cover):
        return []
    common={"label":"Estante uCAD — lista de corte","diagnostic":True,
            "bookcase_unverified":True,"draft":None,"focus":None}
    result=inspect(doc)
    if not result:
        return [{**common,"status":"Estante identificada • cotas não confirmadas",
                 "note":"Confira as unidades, a lista de corte e a montagem no PDF original. Nenhum SKP liberado."}]
    count=sum(p["quantity"] for p in result["cut_rows"].values())
    shelf=result["cut_rows"]["C"]["size_mm"]
    x=result["horizontal_shelf_start_mm"]
    return [{**common,"ucad_shelf_answers":result,"status":f"{count} chapas verificadas • montagem incompleta",
             "note":f"A lista (pág. 2) dá {shelf[0]} × {shelf[1]} × {shelf[2]} mm para "
                    f"tampo, base e prateleiras. A montagem (pág. 4) confirma encaixe entre as laterais, "
                    f"a {x} mm da face esquerda externa. Faltam as alturas das prateleiras e a posição "
                    "em profundidade do rodapé. A revisão pode salvar só as quatro prateleiras após confirmar as posições."}]



def position_shelves(report, raw_heights, *, flush_confirmed):
    """Four interior shelves only; do not assign any unanswered coordinates."""
    if flush_confirmed is not True:
        raise ValueError("Confirme se as quatro prateleiras ficam rentes à frente das laterais.")
    fields=[field.strip() for field in raw_heights.split(";")]
    if len(fields)!=4 or not all(re.fullmatch(r"[0-9]{1,4}(?:[.,][0-9]{1,3})?", v) for v in fields):
        raise ValueError("Informe quatro alturas em mm, da menor para a maior, separadas por ponto e vírgula.")
    levels=[Fraction(v.replace(",",".")) for v in fields]
    shelf=report["cut_rows"]["C"]
    w,d,t=shelf["size_mm"]
    x=report["horizontal_shelf_start_mm"]
    W,D,H=report["overall_mm"]
    skin=report["cut_rows"]["A"]["size_mm"][2]
    if (report.get("technical_export_allowed") is not False or shelf["quantity"]!=6
            or 2*x+w!=W or d+skin!=D):
        raise ValueError("A lista de corte não foi confirmada.")
    # Check only the cabinet envelope and mutual overlap. Other boards are not modeled.
    if levels[0]<=0 or levels[-1]+t>=H or any(b-a<t for a,b in zip(levels,levels[1:])):
        raise ValueError("As prateleiras se sobrepõem, estão fora da caixa ou fora de ordem.")
    return {"unit":"mm","overall_mm":[w,d,float(levels[-1]-levels[0]+t)],"questions":[],
            "warnings":["Só as prateleiras. Alturas informadas por você. Sem validação de fabricação."],
            "pieces":[{"name":f"REVISAO NAO FABRICAR - Prateleira {i} - altura informada",
                       "shape":"box","origin_mm":[x,0,float(z)],"size_mm":[w,d,t]}
                      for i,z in enumerate(levels,1)]}


def save_review(folder, report, raw_heights, *, flush_confirmed):
    model=position_shelves(report,raw_heights,flush_confirmed=flush_confirmed)
    spec,parts,_,_=parse_geometry(model)
    for part,piece in zip(parts,model["pieces"],strict=True):
        part.xyz=tuple(piece["origin_mm"])
    folder=Path(folder)
    base=free_stem(folder,"Forma3D_REVISAO_NAO_FABRICAR_uCAD_4_prateleiras",[".skp"])
    path=folder/(base+".skp")
    write_new_file(path,lambda target: skp(spec,parts,target,camera_origin_mm=(0,0,0),show_dimensions=False))
    return path
