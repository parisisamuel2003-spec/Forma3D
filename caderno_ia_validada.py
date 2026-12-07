"""Replay a synthetic IA run through the native-caption evidence gate."""
import argparse
from collections import Counter
import json
from pathlib import Path

import fitz

from caderno_cotas import score
from cota_confirmada import check_proposal


def notebook_captions(path):
    """Extract the caption bands of this workbook, not arbitrary PDF layouts."""
    columns={}
    with fitz.open(path) as doc:
        pg=doc[0]
        flags=fitz.TEXT_PRESERVE_LIGATURES|fitz.TEXT_PRESERVE_WHITESPACE
        for block in pg.get_text('dict',flags=flags)['blocks']:
            if block['type']!=0:
                continue
            for line in block['lines']:
                x,y,right,_=line['bbox']
                if not 265<y<340:
                    continue
                side='esquerda' if x<pg.rect.width/2 else 'direita'
                text=''.join(s['text'] for s in line['spans']).strip()
                if text:
                    columns.setdefault(side,[]).append((y,text,right))
        # A line crossing the other item's column boundary is ambiguous.
        crowded=len(columns)>1 and any(r>=pg.rect.width/2 for _,_,r in columns.get('esquerda',[]))
    if crowded:
        return {}
    return {('único' if len(columns)==1 else side):[v for _,v,_ in sorted(rows)]
            for side,rows in columns.items()}


def replay(root,predictions):
    raw={}
    checked={}
    recovered={}
    audit={}
    for path in sorted((root/'avaliacao').glob('*.pdf')):
        original=predictions.get(path.name,{})
        raw[path.name]=original
        evidence=notebook_captions(path)
        checked[path.name],details=check_proposal(evidence,original)
        recovered[path.name],_=check_proposal(evidence,original,recover=True)
        audit[path.name]=details
    gold=json.loads((root/'gabarito-reservado.json').read_text(encoding='utf-8'))
    return {'bruto':score(gold,raw),'so_conferido':score(gold,checked),
            'leitura_conferida':score(gold,recovered),'auditoria':audit}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('caderno',type=Path)
    parser.add_argument('respostas',type=Path)
    parser.add_argument('saida',type=Path)
    args=parser.parse_args()
    result=replay(args.caderno,json.loads(args.respostas.read_text(encoding='utf-8')))
    args.saida.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v['total'] for k,v in result.items() if k!='auditoria'},ensure_ascii=True))


if __name__=='__main__':
    main()
