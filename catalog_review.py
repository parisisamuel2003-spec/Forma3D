"""Export only verified drawer components, for review rather than fabrication."""
from copy import deepcopy
import re
from pathlib import Path

from drawer_details import NEXT
from engine import parse_geometry, skp
from export_files import free_stem, write_new_file


def write_linked_review(result, tag, folder):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{3,31}',tag):
        raise ValueError('Identificação do gaveteiro inválida.')
    draft=result.get('visual_draft',{})
    if (result.get('caption_verified_views') is not True or result.get('questions')!=[NEXT]
            or draft.get('kind')!='partial' or draft.get('native_reference_volume')):
        raise ValueError('Vistas não confirmadas. Nenhuma peça foi salva.')
    data=deepcopy(draft['model'])
    for piece in data['pieces']:
        piece['name']='REVISAO - NAO FABRICAR - '+piece['name']
    spec,parts,questions,_=parse_geometry(data)
    if questions or not parts:
        raise ValueError('Nenhuma peça cotada disponível.')
    folder=Path(folder)
    base=f'Forma3D_REVISAO_NAO_FABRICAR_{tag}'
    suffix='.skp'
    target=folder/(free_stem(folder,base,[suffix])+suffix)
    write_new_file(target,lambda path:skp(spec,parts,path))
    return target
