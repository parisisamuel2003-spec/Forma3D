"""Reconcile review volumes from explicit part-coordinate tables in a native PDF.

This is a narrowly defined exchange format. The paper drawing's scale and any
photographs are ignored. An absent thickness may be confirmed only when the
other endpoint and the declared thickness axis are already known.
"""
import re
import unicodedata

from cabinet_projection_merge import VIEWS, reconcile

_HEAD = re.compile(r"armario (?:reto|retangular)\s*[-:–]\s*(?:vista )?(frente|planta|corte)")
_ORIGIN = re.compile(r"(?:projecao ortogonal\.\s*)?cotas em mm a partir da mesma origem\.?")
_NUM = r"\d{1,5}(?:[.,]\d{1,3})?"
_COL = rf"([XYZ])\s+({_NUM}|\?)\s*:\s*({_NUM}|\?)"
_ROW = re.compile(rf"([A-Z][A-Z0-9_-]{{0,11}})\s*\|\s*([^|\r\n]{{1,72}}?)\s*\|\s*"
                  rf"([XYZ])\s*\|\s*{_COL}\s*\|\s*{_COL}")
_ANSWER = re.compile(rf"({_NUM})\s*(?:mm)?", re.I)
_MISSING = "Faltam as três vistas identificadas e a declaração de origem comum em milímetros."
_WARN = ("Modelo de revisão: apenas volumes retangulares nas posições explícitas. "
         "Sem encaixes, furos, ferragens ou liberação de fabricação.")


def _norm(text):
    return " ".join("".join(c for c in unicodedata.normalize("NFKD",text.casefold())
                            if not unicodedata.combining(c)).split())


def inspect(doc):
    if doc.needs_pass or not 1<=len(doc)<=12:
        return None
    pages=[(p.number+1,p.rotation,[s.strip() for s in p.get_text(sort=False).splitlines()
                                  if s.strip()]) for p in doc]
    starts=[_HEAD.fullmatch(_norm(lines[0])) if lines else None for _,_,lines in pages]
    if not any(header and (any(_ORIGIN.fullmatch(_norm(line)) for line in lines[1:3])
                           or any(_ROW.fullmatch(line) for line in lines[1:]))
               for (_,_,lines),header in zip(pages,starts)):
        return None
    if len(pages)!=3 or any(t is None for t in starts):
        return {"error":_MISSING}
    parts,views,source_pages={},{},{}
    for (page,rotation,lines),header in zip(pages,starts):
        view=header[1]
        if (rotation or view in views or len(lines)<3 or len(lines)>42
                or not _ORIGIN.fullmatch(_norm(lines[1]))):
            return {"error":_MISSING}
        rows={}
        for line in lines[2:]:
            m=_ROW.fullmatch(line)
            if not m:
                return {"error":f"Confira a tabela da vista {view}: uma linha não identifica a peça, o eixo de espessura e os dois intervalos."}
            part,label,normal,x,a,b,y,c,d=m.groups()
            label=" ".join(label.split())
            if not label or part in rows or {x.lower(),y.lower()}!=VIEWS[view]:
                return {"error":f"Confira os identificadores ou eixos duplicados na vista {view}."}
            identity=(label,normal.lower())
            if parts.setdefault(part,identity)!=identity:
                return {"error":f"A peça {part} tem nomes ou eixos de espessura diferentes entre as vistas."}
            def limits(low,high):
                return tuple(None if val=="?" else val for val in (low,high))
            rows[part]={x.lower():limits(a,b),y.lower():limits(c,d)}
        views[view]=rows
        source_pages[view]=page
    return {"parts":parts,"views":views,"source_pages":source_pages}


def _diagnostic(note):
    entry=dict(label="Armário reto • montagem não confirmada",status="Sem exportação de geometria",
               note=note,draft=None,focus=None,diagnostic=True,projection_unverified=True)
    return {"unit":"mm","overall_mm":[],"pieces":[],"questions":[],"warnings":[],
            "pdf_caption_items":[entry]}


def review(evidence, replies):
    """Return positioned review pieces, thickness questions, or a hard diagnostic."""
    if error:=evidence.get("error"):
        return _diagnostic(error)
    parts,views=evidence["parts"],evidence["views"]
    trial=reconcile(parts,views)
    if trial["conflicts"]:
        return _diagnostic("\n".join(trial["conflicts"]))
    questions={}
    unplaced=[]
    for part_id,axis,_ in trial["pending"]:
        label,normal=parts[part_id]
        ends={i for v in views.values() if axis in v[part_id]
              for i,n in enumerate(v[part_id][axis]) if n is not None}
        if normal!=axis or len(ends)!=1:
            unplaced.append(f"Informe o intervalo {axis.upper()} de {label} em uma vista cotada.")
        else:
            questions[f"Espessura de {label} ({part_id}), em mm?"]=(part_id,axis)
    if unplaced:
        return _diagnostic("\n".join(unplaced))
    values={}
    for q,key in questions.items():
        text=replies.get(q,"")
        if isinstance(text,str) and (m:=_ANSWER.fullmatch(text.strip())):
            n=m[1].replace(",",".")
            if 1<=float(n)<=100:
                values[key]=n
    if len(values)!=len(questions):
        return {"unit":"mm","overall_mm":[],"pieces":[],"questions":list(questions),
                "warnings":["Confira no desenho e preencha apenas a espessura pedida (1 a 100 mm)."],"projection_review":True}
    result=reconcile(parts,views,values)
    if (conflicts:=result["conflicts"]) or not result["model"]:
        return _diagnostic("\n".join(conflicts) or "A montagem não fechou com as cotas informadas.")
    model=result["model"]
    for p in model["pieces"]:
        p["name"]="REVISAO NAO FABRICAR - "+p["name"]
    pages=evidence["source_pages"]
    model.update(warnings=[_WARN],source_pages=pages,
                 technical_export_allowed=False,confirmed_thickness=list(questions),
                 projection_trace={
                     "format":"three_view_coordinates_mm_v1",
                     "pages":pages.copy(),
                     "confirmed_thickness":[{"part_id":part,"axis":axis,"mm":float(mm)}
                                             for (part,axis),mm in values.items()]})
    return {**model,"visual_draft":{"kind":"measured_parts","model":model}}
