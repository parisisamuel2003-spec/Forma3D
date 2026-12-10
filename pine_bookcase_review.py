"""Native cut list and explicit assembly dimensions for a plain bookcase.

This reader targets a documented layout, not every furniture plan. It keeps
nominal backing thickness labeled and never exports a fabrication model.
"""
from pathlib import Path
import re

import fitz

from engine import parse_geometry, skp
from export_files import free_stem, write_new_file
from shelf_chain_assembly_review import inches

_LABEL = r"(?:\d{1,3}(?:-\s*\d{1,2}/\d{1,2})?|\d{1,2}/\d{1,2})"
_COLUMNS = ("Part", "Name", "Qty", "Thick", "Width", "Length", "Stock", "Notes")


def _inch(raw):
    return inches(re.sub(r"-\s*", " ", raw.strip().removesuffix('"')) + '"')


def _text(page):
    return " ".join(page.get_text().casefold().split())


def _one(pages, rx):
    found = [(i+1,m) for i,t in enumerate(pages) for m in re.finditer(rx,t)]
    if len(found) != 1:
        raise ValueError("Falta uma cota única ou as fontes se contradizem.")
    return found[0]


def _cut_list(page):
    words = page.get_text("words")
    headings = []
    for x,y,*_,token,_,_,_ in words:
        if token != "Part":
            continue
        row = sorted((w[0],w[4]) for w in words if abs(w[1]-y)<1 and w[0]>=x-.5)
        if tuple(k for _,k in row[:8]) == _COLUMNS:
            headings.append((y,[x for x,_ in row[:8]]))
    if len(headings)!=1:
        return None
    table_y, cols = headings[0]
    marks = sorted((y,token) for x,y,_,_,token,*_ in words
                   if abs(x-cols[0])<1 and table_y<y<table_y+230 and token in "ABCD" and len(token)==1)
    if [token for _,token in marks] != list("ABCD"):
        return None
    out = []
    for j, (y,_) in enumerate(marks):
        end = marks[j+1][0] if j<3 else y+28
        vals = []
        for x in cols[2:6]:
            t = " ".join(k for _,k in sorted((v,k) for u,v,_,_,k,*_ in words
                                             if abs(u-x)<1 and y-1<=v<end-1))
            vals.append(t)
        q,*cuts=vals
        if not q.isdigit() or any(not re.fullmatch(_LABEL+'"', k) for k in cuts):
            return None
        out.append((int(q),*map(_inch,cuts)))
    return out


def assemble(path):
    with fitz.open(path) as doc:
        return assemble_document(doc)


def assemble_document(doc):
    if doc.needs_pass or not 5<=len(doc)<=30 or any(p.rotation for p in doc):
        raise ValueError("O PDF não atende ao formato de revisão.")
    pages = [_text(p) for p in doc]
    list_hits = [(p.number+1,rows) for p in doc if (rows:=_cut_list(p))]
    if len(list_hits)!=1:
        raise ValueError("A lista de corte não pôde ser vinculada ao desenho.")
    cut_page, rows = list_hits[0]
    if not ("small bookcase plan" in pages[0] and "all sizes in inches" in pages[cut_page-1]
            and "at the nominal 1/4 in. thickness" in pages[cut_page-1]):
        raise ValueError("O tipo de móvel, a unidade ou o fundo nominal não foi confirmado.")
    envelope_page, envelope = _one(pages, rf"overall size ({_LABEL}) w × ({_LABEL}) d × ({_LABEL}) h in\.")
    height_page, undersides = _one(pages, rf"underside of each board sit ({_LABEL}), ({_LABEL}), ({_LABEL}) and ({_LABEL}) in\. from the bottom end")
    gap_page, gaps = _one(pages, rf"openings of ({_LABEL}), ({_LABEL}) and ({_LABEL}) in\., from the bottom up")
    kick_page, kick = _one(pages, rf"slide it under the bottom board, ({_LABEL}) in\. back from the front edge")
    back_page, back = _one(pages, rf"hold the panel ({_LABEL})\" in from each side and from the top\. the bottom edge lines up with the underside of the bottom board")
    if not (any("keep the front edges flush" in t for t in pages)
            and any("check that the front edges are flush" in t for t in pages)
            and any("glue on the back edges" in t for t in pages)):
        raise ValueError("Frentes alinhadas ou fundo aplicado não comprovados.")
    front_page, front = _one(pages, rf"the case is ({_LABEL}) in\. wide: a ({_LABEL}) in\. board between two ({_LABEL}) in\. sides\.")
    diagram_page, diagram = _one(pages, rf"the back is ({_LABEL}) × ({_LABEL}) in\. it covers the case from the underside of the bottom board to ({_LABEL}) in\. below the top\.")
    w,d,h=map(_inch,envelope.groups())
    levels=tuple(map(_inch,undersides.groups()))
    clear=tuple(map(_inch,gaps.groups()))
    kick_note_page, kick_note = _one(pages, rf"sits under the bottom, ({_LABEL}) in\. back\.")
    r,e=_inch(kick[1]),_inch(back[1])
    (qa,st,sd,sh),(qb,bt,bd,bw),(qc,kt,kh,kw),(qd,ft,fw,fh)=rows
    if not ((qa,qb,qc,qd)==(2,4,1,1) and h==sh==levels[-1]+bt
            and w==2*st+bw and d==sd+ft and sd==bd and bw==kw
            and levels[0]==kh and r+kt<=sd and cut_page==kick_note_page and _inch(kick_note[1])==r
            and tuple(b-a-bt for a,b in zip(levels,levels[1:]))==clear
            and fw+2*e==w and levels[0]+fh+e==h
            and tuple(map(_inch,front.groups()))==(w,bw,st)
            and tuple(map(_inch,diagram.groups()))==(fw,fh,e)):
        raise ValueError("A lista, as vistas e as cotas de montagem não fecham.")

    def mm(*v):
        return [float(n*127/5) for n in v]

    items=[("Lateral esquerda",(0,0,0),(st,sd,sh)),
           ("Lateral direita",(w-st,0,0),(st,sd,sh)),
           *((label,(st,0,z),(bw,bd,bt))
             for label,z in zip(("Base","Prateleira 1","Prateleira 2","Tampo"),levels)),
           ("Rodapé",(st,r,0),(kw,kt,kh)),
           ("Fundo nominal",(e,sd,levels[0]),(fw,ft,fh))]
    return {"unit":"mm","overall_mm":mm(w,d,h),"questions":[],
            "warnings":["Fundo com espessura nominal da lista. Sem usinagem, ferragens ou validação física."],
            "technical_export_allowed":False,
            "source_pages":dict(cuts=cut_page,overall=envelope_page,levels=height_page,
                                gaps=gap_page,kick=kick_page,back=back_page,front=front_page,back_view=diagram_page),
            "pieces":[{"name":"REVISAO NAO FABRICAR - "+label,"shape":"box",
                       "origin_mm":mm(*o),"size_mm":mm(*size)} for label,o,size in items]}


def entries(doc):
    if doc.needs_pass or not 5<=len(doc)<=30:
        return []
    cover = _text(doc[0])
    if not ("small bookcase plan" in cover and "assembleandearn.com" in cover):
        return []
    try:
        model = assemble_document(doc)
    except (ValueError, RuntimeError):
        return [{"label":"Estante reta — cotas não confirmadas",
                 "status":"Estante reconhecida • sem modelo 3D",
                 "note":"A lista, as vistas ou o posicionamento não fecharam. Importe o PDF completo com as cotas originais.",
                 "draft":None, "focus":None, "diagnostic":True, "bookcase_unverified":True}]
    return [{"label":"Estante reta — oito chapas",
             "status":"8 peças posicionadas • revisão",
             "note":"Cotas lidas no PDF. Espessura do fundo nominal. Não inclui furos, ferragens ou validação de fabricação.",
             "draft":{"kind":"partial","model":model}, "focus":None,
             "diagnostic":True, "bookcase_review":model}]


def save(path, folder):
    return save_model(assemble(path), folder)


def save_model(model, folder):
    if (model.get("technical_export_allowed") is not False or not model.get("source_pages")
            or len(model.get("pieces", [])) != 8):
        raise ValueError("A estante não foi confirmada para revisão.")
    spec,parts,questions,_=parse_geometry(model)
    if questions or len(parts)!=8:
        raise ValueError("A estante não foi confirmada para revisão.")
    folder=Path(folder)
    base="Forma3D_REVISAO_NAO_FABRICAR_Estante_8_pecas"
    target=folder/(free_stem(folder,base,[".skp"])+".skp")
    write_new_file(target, lambda p:skp(spec,parts,p,show_dimensions=False))
    return target
