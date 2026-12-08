"""Identify explicitly titled drawer views without borrowing dimension labels."""
import re

from labelled_dimensions import normalized

_FRONT = r'(?:vista\s+)?frontal|frente'
_CUT = r'corte(?:\s+lateral)?(?:\s+[a-z][a-z0-9-]*)?'


def drawer_views_present(text):
    rows = [row.strip() for row in normalized(text).splitlines()]
    # Either both labels name the furniture, or a drawer-specific title
    # accompanies explicitly labelled views on a sheet with no other item ID.
    named = lambda view: any(re.fullmatch(r'gaveteiro\s*[-–:]\s*(?:'+view+r')',row) for row in rows)
    if named(_FRONT) and named(_CUT):
        return True
    codes = set(re.findall(r'^([a-z][a-z0-9 ]+)\s+\(([a-z0-9-]+)\)$','\n'.join(rows),re.M))
    return (len(codes)==1 and next(iter(codes))[0].strip()=='gaveteiro'
            and any(re.fullmatch(r'(?:'+_FRONT+r')',row) for row in rows)
            and any(re.fullmatch(_CUT,row) for row in rows))


def review():
    return {
        'unit':'mm','overall_mm':[],'pieces':[],
        'questions':['Importe um recorte da frente e outro do corte do mesmo gaveteiro, com as linhas de cota e medidas legíveis.'],
        'warnings':['O app encontrou as vistas, mas não confirmou quais medidas pertencem a cada peça. Nenhum SKP foi liberado.'],
        'caption_refinement':True,
        'caption_detail':{
            'heading':'Frente e corte identificados no PDF',
            'button':'Adicionar recortes cotados',
            'status':'Vistas do gaveteiro identificadas. Peças ainda não confirmadas.'
        }
    }

