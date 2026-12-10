"""Review-only assembly from a supported imperial cut-sheet/spacer layout.

Do not apply this adapter to arbitrary shelving. Dimensions must close across
the material list, numbered cuts, assembly and pilot holes. The raster label
only establishes centering; numeric evidence must come from native PDF text.
"""
import re
from pathlib import Path

from engine import parse_geometry, skp
from export_files import free_stem, write_new_file
from shelf_chain_assembly_review import inches

LAYOUT = "stock_spacer_bookcase"
_I = r'(\d{1,3}(?:[ -]\d{1,2}/\d{1,2})?|\d{1,2}/\d{1,2})\s*"'
_F = r"(\d{1,2})\s*'\s*x\s*(\d{1,2})\s*'"
_NUMBERS = ("zero one two three four five six seven eight nine ten eleven twelve "
            "thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty").split()
_N = "(" + "|".join(_NUMBERS[1:]) + r"|[1-9]\d?)"
_WARN = ("Revisão de volumes nominais. Sem arredondamentos, cortes de usinagem, "
         "furos, ferragens ou validação para fabricação.")


def _text(t):
    return " ".join(t.casefold().translate(str.maketrans('’′”″×', "''\"\"x")).split())


def _match(p, s):
    matches = list(re.finditer(p, s))
    if len(matches) != 1:
        raise ValueError("Falta uma cota ou instrução inequívoca.")
    return matches[0].groups()


def _i(s):
    return inches(s.replace("-", " ") + '"')


def _n(s):
    return int(s) if s.isdigit() else _NUMBERS.index(s)


def _feet(wh):
    return tuple(int(v)*12 for v in wh)


def _fit(row, strip_length, kerf):
    return row[0]*row[1] + (row[0]-1)*kerf <= strip_length


def _one_page(pages, *phrases):
    result = [(i,t) for i,t in enumerate(pages) if all(p in t for p in phrases)]
    if len(result) != 1:
        raise ValueError("Não foi encontrada uma única página por função.")
    return result[0]


def _assemble(pages, read_label):
    cut_no,cut = _one_page(pages,"bookcase directions","for side panels","back pieces can be cut")
    list_no,stock = _one_page(pages,"lumber cut sheet","shelves & side panels:","backs:")
    prep_no,prep = _one_page(pages,"prepare to assemble","pairs of pilot holes:","used as shelf spacers")
    assembly_no,asm = _one_page(pages,"bookcase assembly","shelves in between","shelf position")
    if len({cut_no,list_no,prep_no,assembly_no}) != 4:
        raise ValueError("Funções das páginas misturadas.")

    thick,fw,fl = _match(rf'one sheet of {_I} high grade plywood[^.]*?measuring {_F}',cut)
    back,bw,bl = _match(rf'one sheet of {_I} fiberboard or plywood backing, measuring {_F}',cut)
    sfw,sfl,sthick,gap = _match(rf'{_F} sheet of {_I} high grade plywood[^.]*?\({_I} allowed for saw blade\)',stock)
    bfw,bfl,bthick = _match(rf'backs: {_F} sheet of {_I} fiberboard or plywood',stock)
    bat,only_back = (_match(rf'\b{_N} bookcases can be cut',cut)[0],
                     _match(rf'\b{_N} back pieces can be cut',cut)[0])
    mat_space,mat_depth = map(_i, _match(rf'\bscrap plywood to make two {_I}\s*x\s*{_I} spacers',cut))
    tc,start,s,l,h,l2 = map(_i, _match(rf'through {_I} plywood {_I} from edge\. this will result in one {_I}\s*x\s*{_I}\s*strip and one {_I}\s*x\s*{_I}\s*strip',cut))
    ss,n1,sd = _match(rf'from the {_I}\s*strip, cut {_N} pieces, each measuring {_I}\s*-?wide for shelves',cut)
    hs,n2,sw2,sd2 = _match(rf'from the {_I}\s*strip, cut {_N} more {_I}\s*x\s*{_I} pieces for shelves',cut)
    hh,n3,hd = _match(rf'from the remaining {_I}\s*strip, cut {_N} pieces, each measuring {_I}\s*-?wide for side panels',cut)
    bstart,ba,bl1,bb,bl2 = map(_i,_match(rf'length-wise through backing material {_I} from edge\. this will result in one {_I}\s*x\s*{_I}\s*strip and one {_I}\s*x\s*{_I}\s*strip',cut))
    back_rows = re.findall(rf'from the {_I}\s*strip, cut {_N} pieces, each measuring {_I}\.',cut)
    if len(back_rows)!=2:
        raise ValueError("Os cortes do fundo não são únicos.")
    (ba2,n4,bb2),(bb3,n5,ba3) = sorted(
        [(_i(k),_n(n),_i(v)) for k,n,v in back_rows], key=lambda r:r[0]!=ba)
    t,f,k,sd,hd = map(_i,(thick,back,gap,sd,hd))
    case_qty = _n(bat)
    rows = (_n(n1),_n(n2),_n(n3))
    if not (t==_i(sthick)==tc and f==_i(bthick)
            and (s+h+k,l)==_feet((fw,fl))==_feet((sfw,sfl)) and l==l2
            and (ba+bb+k,bl1)==_feet((bw,bl))==_feet((bfw,bfl)) and bl1==bl2
            and s==start==_i(ss)==_i(sw2) and h==_i(hs)==_i(hh) and sd==_i(sd2)
            and ba==bstart==ba2==ba3 and bb==bb2==bb3 and ba!=bb
            and s!=h and s>0 and f<t and sd<=hd
            and sum(rows[:2])==case_qty*3 and rows[2]==case_qty*2
            and n4+n5==_n(only_back) and all(_fit(r,v,k) for r,v in
                (((rows[0],sd),l),((n4,bb),bl1),((n5,ba),bl2)))
            and rows[1]*sd+rows[2]*hd+(rows[1]+rows[2]-1)*k<=l2):
        raise ValueError("Lista, estoques e cotas de corte não fecham.")

    top,mid,bottom = map(_i, _match(rf'top: {_I} from bottom middle: {_I} from bottom bottom: {_I} from bottom',prep))
    prep_depth,spacer = map(_i,_match(rf'cut two pieces of {_I} scrap lumber {_I} long to be used as shelf spacers',prep))
    rise, = map(_i,_match(rf'to space the bottom shelf {_I} off the ground',asm))
    sp1, = map(_i,_match(rf'lining up {_I} spacers along inside surfaces of side panels, with ends against bottom shelf',asm))
    sp2, = map(_i,_match(rf'relocate {_I} spacers above middle shelf to determine top shelf position',asm))
    levels = (rise,rise+t+spacer,rise+2*(t+spacer))
    offsets = tuple(p-z for p,z in zip((bottom,mid,top),levels))
    if not ("two side panels and three shelves in between" in asm
            and "temporarily place the top shelf flush with the bottom of the side panels" in asm
            and "glue along back edges of side panels and shelves" in asm
            and "line up top edge of back with tops of side panels" in asm
            and rise==t and spacer==mat_space==sp1==sp2 and prep_depth==mat_depth
            and offsets[0]==offsets[1]==offsets[2] and 0<offsets[0]<t
            and levels[-1]+t<=h):
        raise ValueError("Os espaçadores, furos-piloto ou alinhamentos não fecham.")
    width = s+2*t
    back_fit = [(x,z) for x,z in ((ba,bb),(bb,ba))
                if s<=x<=width and 0<=h-z<levels[0]+t
                and (width-x)/2<t]
    if len(back_fit)!=1:
        raise ValueError("A orientação do fundo não é inequívoca.")
    labels = [_text(line) for line in read_label(prep_no).splitlines() if line.strip()]
    centered = r'^centered\s*(?:[-–—:]\s*)?left\s*(?:&|and)\s*right\b'
    if not any(re.match(r'flush back with top\b',line) and
               re.match(centered,next_line)
               for line,next_line in zip(labels,labels[1:]+[''])):
        raise ValueError("Centralização e alinhamento do fundo não lidos no desenho.")
    bwidth,bheight = back_fit[0]

    def mm(*coords):
        return [float(v*127/5) for v in coords]

    parts = [("Lateral esquerda",(0,0,0),(t,hd,h)),
             ("Lateral direita",(width-t,0,0),(t,hd,h))]
    parts.extend((f"Prateleira {i}",(t,hd-sd,z),(s,sd,t))
                 for i,z in enumerate(levels,1))
    parts.append(("Fundo nominal",((width-bwidth)/2,hd,h-bheight),(bwidth,f,bheight)))
    return {"unit":"mm","overall_mm":mm(width,hd+f,h),"questions":[],"warnings":[_WARN],
            "technical_export_allowed":False,"review_layout":LAYOUT,
            "source_pages":dict(cuts=cut_no+1,stock=list_no+1,spacers=prep_no+1,
                                back_label=prep_no+1,assembly=assembly_no+1),
            "pieces":[dict(name="REVISAO NAO FABRICAR - "+name,shape="box",
                           origin_mm=mm(*xyz),size_mm=mm(*dims)) for name,xyz,dims in parts]}


def entries(doc, read_english_page):
    if doc.needs_pass or not 5<=len(doc)<=18:
        return []
    try:
        pages = [_text(p.get_text()[:14000]) for p in doc]
        if not any("bookcase directions" in t and "back pieces can be cut" in t for t in pages):
            return []
        if any(p.rotation for p in doc):
            raise ValueError("O plano contém páginas giradas.")
        model = _assemble(pages, lambda i:read_english_page(doc[i]))
    except (OSError,ValueError,RuntimeError) as exc:
        return [dict(label="Estante com espaçadores • cotas não confirmadas",
                     status="Sem modelo 3D de revisão",
                     note=str(exc) if isinstance(exc,ValueError) else "Não foi possível ler o PDF ou o OCR local em inglês.",
                     draft=None,focus=None,
                     diagnostic=True,bookcase_unverified=True)]
    return [dict(label="Estante de compensado com espaçadores • seis chapas",
                 status="6 peças posicionadas • revisão",note=_WARN,
                 draft={"kind":"partial","model":model},focus=None,
                 diagnostic=True,bookcase_review=model)]


def save_model(model, folder):
    if (model.get("review_layout") != LAYOUT or model.get("technical_export_allowed") is not False
            or not model.get("source_pages") or len(model.get("pieces",[]))!=6):
        raise ValueError("A estante não foi confirmada para revisão.")
    spec,parts,questions,_=parse_geometry(model)
    if questions or len(parts)!=6:
        raise ValueError("A estante não foi confirmada para revisão.")
    folder=Path(folder)
    target=folder/(free_stem(folder,"Forma3D_REVISAO_NAO_FABRICAR_Estante_6_pecas",[".skp"])+".skp")
    write_new_file(target,lambda p:skp(spec,parts,p,show_dimensions=False))
    return target
