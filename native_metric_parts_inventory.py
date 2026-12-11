"""Read ruled native-PDF parts inventories with explicit millimetre columns.

This route deliberately produces no geometry or assembly positions.
"""
import re
import unicodedata
from decimal import Decimal


_FIELDS={"n°":"id","nº":"id","n.o":"id","no":"id","numero":"id","item":"id",
         "descricao":"name","comprimento":"length","largura":"width",
         "espessura":"thickness","quantidade":"quantity","qtd":"quantity",
         "descricao descripcion description":"name","qtd ctd qty":"quantity",
         "comprimento largo length":"length","largura ancho width":"width",
         "espessura grosor thickness":"thickness"}
_MM_GROUP=re.compile(r"dimensoes \(mm\)(?:\s*\|\s*dimensiones \(mm\)\s*\|\s*dimensions \(mm\))?")
_OPTIONAL={"codigo","caixa caja box"}
_SIZE={"length","width","thickness"}
_MUST={"id","name","quantity"}|_SIZE
_NUMBER=re.compile(r"[0-9]{1,4}(?:[,.][0-9]{1,2})?")
_ID=re.compile(r"[0-9]{1,4}")
_QUANTITY=re.compile(r"[0-9]{1,2}")


def _norm(s):
    s=unicodedata.normalize("NFD",(s or "").casefold())
    return " ".join("".join(c for c in s if not unicodedata.combining(c)).split())


def _clean(s):
    return " ".join((s or "").split())


def _close(a,b):
    return abs(a-b)<=.85


def _header(data,index,geometry):
    content=[_norm(x) for x in data[index]]
    fields={}
    metric=set()
    groups=[i for i,label in enumerate(content) if _MM_GROUP.fullmatch(label)]
    if len(groups)>1:
        return None
    group=groups[0] if groups else None
    if group is not None:
        if index+1>=len(data) or group+2>=len(content):
            return None
        child=list(map(_norm,data[index+1]))
        if len(child)!=len(content) or any(v for i,v in enumerate(child) if not group<=i<=group+2):
            return None
        if any(content[i] for i in (group+1,group+2)):
            return None
        parent=geometry[index][group]
        cols=geometry[index+1][group:group+3]
        if not parent or not all(cols):
            return None
        if not (_close(parent[0],cols[0][0]) and _close(parent[2],cols[-1][2])
                and _close(parent[3],cols[0][1]) and all(_close(a[2],b[0]) for a,b in zip(cols,cols[1:]))):
            return None
        if {_FIELDS.get(x) for x in child[group:group+3]}!=_SIZE:
            return None
        content[group:group+3]=[x+" (mm)" for x in child[group:group+3]]
    for i,label in enumerate(content):
        key=_FIELDS.get(label.removesuffix(" (mm)"))
        if label in _OPTIONAL:
            continue
        if key not in _MUST or key in fields:
            return None
        if label.endswith(" (mm)"):
            if key not in _SIZE:
                return None
            metric.add(key)
        fields[key]=i
    if fields.keys()!=_MUST or metric!=_SIZE:
        return None
    return fields,index+(2 if groups else 1)


def _read_table(table,page):
    if not (3<=table.row_count<=87 and 6<=table.col_count<=7):
        return None
    data=table.extract()
    geometry=[row.cells for row in table.rows]
    if len(data)!=len(geometry) or any(len(row)!=table.col_count for row in data+geometry):
        return None
    # Before the headings, permit only empty rows and an explicitly merged
    # full-width banner (e.g. an exploded drawing or the title).
    header=None
    for index,row in enumerate(data[:5]):
        if header:=_header(data,index,geometry):
            break
        banner=geometry[index][0]
        if any(_norm(x) for x in row) and not (
                row[0] and all(c is None for c in geometry[index][1:]) and banner
                and _close(banner[0],table.bbox[0]) and _close(banner[2],table.bbox[2])):
            return None
    if not header:
        return None
    fields,start=header
    axes=[geometry[start-1][fields[k]] or geometry[index][fields[k]] for k in fields]
    if not all(axes):
        return None
    rows=[]
    ids=set()
    closed=False
    for row,cells in zip(data[start:],geometry[start:]):
        if not any(_norm(s) for s in row):
            closed=True
            continue
        if closed or not all(cells[i] for i in fields.values()):
            return None
        if any(not (_close(cells[i][0],ref[0]) and _close(cells[i][2],ref[2]))
               for i,ref in zip(fields.values(),axes)):
            return None
        ident,name,qty=(_clean(row[fields[k]]) for k in ("id","name","quantity"))
        if not (_ID.fullmatch(ident) and _QUANTITY.fullmatch(qty) and 1<=int(qty)<=99
                and 1<=int(ident)<=9999 and int(ident) not in ids
                and 2<=len(name)<=110 and any(c.isalpha() for c in name)):
            return None
        values=[]
        for key in ("length","width","thickness"):
            val=_clean(row[fields[key]])
            if not _NUMBER.fullmatch(val):
                return None
            n=Decimal(val.replace(",","."))
            if not Decimal("0.1")<=n<=(160 if key=="thickness" else 6000):
                return None
            values.append(float(n))
        ids.add(int(ident))
        rows.append(dict(number=int(ident),name=name,dimensions_mm=values,quantity=int(qty)))
    return dict(page=page,rows=rows) if len(rows)>=2 else None


def entries(doc,selected_page=None):
    if doc.needs_pass or not 1<=len(doc)<=250:
        return []
    limited=len(doc)>20
    if limited:
        if not isinstance(selected_page,int) or not 0<=selected_page<len(doc):
            return []
        pages=[doc[selected_page]]
    else:
        pages=doc
    tables=[]
    unresolved=[]
    for page in pages:
        native=_norm(page.get_text())
        if len(native)>12000:
            continue
        if ("lista de pecas" in native and re.search(r"\bm1\s+m2\s+m3\s+(?:qtd|quantidade)\b",native)
                and not all(label in native for label in ("comprimento","largura","espessura"))):
            unresolved.append(page.number+1)
            continue
        if ("comprimento" not in native or "largura" not in native or "espessura" not in native
                or not ("quantidade" in native or "qtd" in native)
                or "descricao" not in native):
            continue
        parsed=[]
        ambiguous=False
        inventory_heading=bool(re.search(r"\b(?:lista|relacao) de pecas\b",native))
        try:
            if page.rotation:
                if inventory_heading:
                    unresolved.append(page.number+1)
                continue
            found=page.find_tables(strategy="lines").tables
            if len(found)<=12:
                for table in found:
                    result=_read_table(table,page.number+1)
                    if result:
                        parsed.append(result)
                    elif table.col_count in (6,7):
                        raw=[_norm(c) for row in table.extract()[:4] for c in row]
                        if all(any(k in cell for cell in raw) for k in ("comprimento","largura","espessura")):
                            ambiguous=True
        except (OSError,ValueError,RuntimeError,AttributeError,IndexError):
            parsed=[]
        if len(parsed)==1 and not ambiguous:
            tables.extend(parsed)
        elif inventory_heading or ambiguous or parsed:
            unresolved.append(page.number+1)
    if not (tables or unresolved):
        return []
    available_pages=[t["page"] for t in tables] if len(tables)>1 else []
    if available_pages:
        # Without a continuation marker, rows on different pages can
        # belong to incompatible product variants. Do not total them.
        tables=[t for t in tables if isinstance(selected_page,int) and t["page"]==selected_page+1]
        limited=True
    total=sum(x["quantity"] for t in tables for x in t["rows"])
    note=["Lista de chapas para conferência. As posições de montagem não vêm da tabela."]
    if available_pages:
        picks=", ".join(map(str,available_pages))
        note.append(f"Listas independentes nas páginas {picks}. Selecione a página do móvel para ler só aquela lista.")
    elif limited:
        note.append("PDF longo: apenas a página selecionada foi lida, sem combinar listas de outros móveis.")
    for t in tables:
        note.append(f"Pág. {t['page']} do PDF · comprimento × largura × espessura")
        for x in t["rows"]:
            dims=" × ".join(f"{v:g}".replace(".",",") for v in x["dimensions_mm"])
            note.append(f"{x['number']}. {x['name']}: {x['quantity']} un. de {dims} mm")
    if unresolved:
        pages=", ".join(map(str,unresolved))
        note.append(f"Não foi possível confirmar as colunas, as unidades ou as linhas na(s) pág. {pages}. Revise o PDF original.")
    report=dict(unit="mm" if tables else None,order=["length","width","thickness"] if tables else None,technical_export_allowed=False,
                tables=tables,unread_pages=unresolved,selected_page_only=limited,available_pages=available_pages)
    status=(f"{total} chapas listadas • sem posição de montagem" if total else
            "Selecione a página da lista" if available_pages else "Lista sem cotas confirmadas")
    return [dict(label="Lista de peças em milímetros" if tables else "Lista de peças para conferir",status=status,note="\n".join(note),
                 diagnostic=True,cut_list_unpositioned=report,draft=None,focus=None)]
