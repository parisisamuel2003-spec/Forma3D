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
    # Preserve the shared cabinet origin from the cotated views instead of
    # rebasing the review components to the minimum occupied coordinate.
    origins=[tuple(piece['origin_mm']) for piece in data['pieces']]
    for part,origin in zip(parts,origins,strict=True):
        part.xyz=origin
    camera=tuple(min(o[i] for o in origins) for i in range(3))
    folder=Path(folder)
    base=f'Forma3D_REVISAO_NAO_FABRICAR_{tag}'
    suffix='.skp'
    target=folder/(free_stem(folder,base,[suffix])+suffix)
    write_new_file(target,lambda path:skp(spec,parts,path,camera_origin_mm=camera,show_dimensions=False))
    return target

def page_summary(items):
    groups = {entry['caption_group'] for entry in items if 'caption_group' in entry}
    count = len(groups) + sum('caption_group' not in entry for entry in items)
    label = 'item reconhecido' if count == 1 else 'itens reconhecidos'
    summary = f'{count} {label} nesta página'
    if groups:
        summary += f' · {len(items)} linhas para revisar, incluindo trechos'
    return summary


def review_text(entry, draft, has_details=False):
    from reference_skp import reference_box
    box = reference_box(draft)
    if entry.get('diagnostic'):
        return entry['note']
    if has_details:
        return ('Já há peças cotadas separadas para revisão. O arquivo não é o móvel completo.\n\n'
                + NEXT)
    if box:
        source, (width, depth, height) = box
        prefix = f'Volume externo de referência: L {width:g} × A {height:g} × P {depth:g} mm.\n\n'
        next_view = {
            'chapa': 'As cotas da vista e do perfil definem somente o tamanho externo. Para fabricar, confira o desenho de usinagem e furação.',
            'painel': 'Para posicionar os ganchos, use uma vista frontal cotada com as posições dos ganchos.',
            'gaveteiro': 'Para separar as peças, use frente e corte lateral cotados das frentes e divisórias deste gaveteiro.',
            'estante': 'Para separar as peças, use a frente cotada com alturas das prateleiras e o corte com profundidades e espessuras.',
            'armario': 'Para montar o armário, use a planta cotada que localiza cada trecho e detalha as quinas. Para as peças internas, use frentes e cortes cotados.',
        }
        if source == 'estante' and draft.get('reference_scope'):
            prefix = prefix.replace(' mm.', ' mm ('+draft['reference_scope']+').')
        return prefix + next_view[source]
    if entry.get('axis_order_mm'):
        missing = []
        if not entry.get('axis_order'):
            missing.append('a ordem das três cotas da legenda (L, A e P)')
        if entry.get('scope_required'):
            missing.append('se as medidas são de uma unidade ou do conjunto')
        if missing:
            return 'Antes de salvar um volume, confirme ' + ' e '.join(missing) + '. Use “Confirmar cotas da estante”.'
    return 'Ainda não há cotas externas confirmadas para este item. Importe uma vista cotada só deste móvel.'
