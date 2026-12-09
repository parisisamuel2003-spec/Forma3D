"""Position a review-only shelf without inventing horizontal coordinates."""
import math
from pathlib import Path

from cabinet_shelf_anchors import VALUE,_mm
from reference_skp import reference_box
from engine import parse_geometry,skp
from export_files import free_stem,write_new_file

NAME='Prateleira posicionada - REVISAO - NAO FABRICAR'


def _valid(n, *, allow_zero=False):
    return (type(n) in (int,float) and math.isfinite(n)
            and (0<=n if allow_zero else 0<n) and n<=15000)


def check(model):
    if not isinstance(model,dict) or model.get('unit')!='mm' or model.get('questions')!=[]:
        return False
    if model.get('review_kind')!='positioned_shelf':
        return False
    body,parts=model.get('cabinet_envelope_mm'),model.get('pieces')
    if not isinstance(body,list) or len(body)!=3 or not all(_valid(n) for n in body):
        return False
    if not isinstance(parts,list) or len(parts)!=1 or not isinstance(parts[0],dict):
        return False
    item=parts[0]
    pos,dims=item.get('origin_mm'),item.get('size_mm')
    if item.get('name')!=NAME or item.get('shape')!='box' or item.get('profile') is not None:
        return False
    if not (isinstance(pos,list) and isinstance(dims,list) and len(pos)==len(dims)==3):
        return False
    if model.get('overall_mm')!=dims or not all(_valid(x) for x in [*pos,*dims]):
        return False
    if not (50<=dims[0]<body[0] and 75<=dims[1]<body[1] and 3<=dims[2]<=80):
        return False
    return all(o+d<=b+1e-8 for o,d,b in zip(pos,dims,body)) and pos[2]+dims[2]<body[2]


def apply(entry, shelf_draft, left_mm, front_mm):
    """Return a positioned 3D review draft if user confirms both offsets."""
    proof=entry.get('shelf') or {}
    z=proof.get('checked_height_mm')
    vertical=proof.get('vertical_position') or {}
    views=vertical.get('views') or []
    ext=entry.get('cabinet_extents')
    if (not _valid(z) or z!=vertical.get('z_mm') or not isinstance(views,list)
        or len({v for v in views if isinstance(v,str) and v.startswith('corte ')})<2):
        return None
    if not isinstance(ext,(tuple,list)) or len(ext)!=3 or not all(_valid(n) for n in ext):
        return None
    checked=reference_box(shelf_draft)
    if not checked or checked[0]!='chapa':
        return None
    dims=list(checked[1])
    if dims[1:] != [proof.get('depth_mm'),proof.get('thickness_mm')]:
        return None
    raw=[VALUE.fullmatch(str(s).strip().lower()) for s in (left_mm,front_mm)]
    if any(t is None for t in raw):
        return None
    pos=[_mm(*t.groups()) for t in raw]+[z]
    depth,width,height=ext
    model={'unit':'mm','overall_mm':dims,'cabinet_envelope_mm':[width,depth,height], 'questions':[],
           'review_kind':'positioned_shelf',
           'warnings':['Largura e posição em planta fornecidas pelo usuário. '
                       'Não inclui as outras peças nem confirma o encaixe.'],
           'pieces':[{'name':NAME,'shape':'box','size_mm':dims,'origin_mm':pos}]}
    if not check(model):
        return None
    return {'kind':'partial','model':model}


def geometry(draft):
    model=draft.get('model')
    if draft.get('kind')!='partial' or not check(model):
        raise ValueError('Posição insuficiente para exportar.')
    spec,parts,questions,_=parse_geometry(model)
    if questions or len(parts)!=1:
        raise ValueError('Modelo de revisão inválido.')
    # The ordinary parser rebases every standalone CAD model to zero.
    parts[0].xyz=tuple(model['pieces'][0]['origin_mm'])
    return spec,parts


def save(draft, folder):
    spec,parts=geometry(draft)
    title='Forma3D_REVISAO_NAO_FABRICAR_Prateleira_posicionada'
    suffix='.skp'
    folder=Path(folder)
    target=folder/(free_stem(folder,title,[suffix])+suffix)
    write_new_file(target,lambda path:skp(spec,parts,path,camera_origin_mm=parts[0].xyz,show_dimensions=False))
    return target
