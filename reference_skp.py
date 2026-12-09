"""Export one labelled native-caption envelope as a separate, nontechnical SKP."""
import math
from pathlib import Path

from engine import parse_geometry, skp
from export_files import free_stem, write_new_file

_NAMES = {'painel': 'Painel', 'gaveteiro': 'Gaveteiro', 'estante':'Estante', 'armario':'Armario', 'chapa':'Chapa', 'volume':'Volume'}


def reference_box(draft):
    """Accept one proof-backed outer box only; never use an AI/raster estimate."""
    if not isinstance(draft, dict) or draft.get('kind') != 'partial':
        return None
    source = draft.get('native_reference_volume')
    if not isinstance(source, str) or source not in _NAMES:
        return None
    model = draft.get('model')
    if (not isinstance(model, dict) or model.get('unit') != 'mm'
            or model.get('questions') != []):
        return None
    dims, pieces = model.get('overall_mm'), model.get('pieces')
    if (not isinstance(dims, list) or len(dims) != 3
            or any(type(n) not in (int,float) or not math.isfinite(n) or not 0 < n <= 15000 for n in dims)
            or not isinstance(pieces,list) or len(pieces) != 1
            or not isinstance(pieces[0],dict)):
        return None
    piece = pieces[0]
    if (piece.get('shape') != 'box' or piece.get('origin_mm') != [0,0,0]
            or piece.get('size_mm') != dims or piece.get('profile') is not None):
        return None
    return source, tuple(dims)


def write_reference_skp(draft, folder):
    reference = reference_box(draft)
    if reference is None:
        raise ValueError('Volume de referência não confirmado.')
    source, dims = reference
    section = draft.get('reference_section')
    segment = f'Trecho {section:02d}' if source in ('armario','chapa') and type(section) is int and 1<=section<=8 else ''
    scope=draft.get('reference_scope')
    if source=='estante' and scope in ('unidade','conjunto'):
        segment=scope.title()
    name = f'REFERENCIA APENAS - NAO FABRICAR - {_NAMES[source]}' + (f' - {segment}' if segment else '')
    model={'unit':'mm','questions':[],'warnings':[],'overall_mm':list(dims),
           'pieces':[{'name':name,'shape':'box','origin_mm':[0,0,0],'size_mm':list(dims)}]}
    spec, parts, _, _ = parse_geometry(model)
    folder = Path(folder)
    base = 'Forma3D_REFERENCIA_NAO_FABRICAR_' + _NAMES[source] + ('_'+segment.replace(' ','_') if segment else '')
    suffix = '.skp'
    target = folder / (free_stem(folder,base,[suffix]) + suffix)
    write_new_file(target, lambda path: skp(spec,parts,path))
    return target