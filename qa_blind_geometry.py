"""Independent synthetic acceptance checks; not a list of supported products."""
import base64
import io
import json
import os
import time
from pathlib import Path
from math import pi,sin,cos
from unittest.mock import patch
from PIL import Image
import fitz
from shapely.geometry import Polygon
from engine import parse_geometry
import vision

def p(s,o,d,poly=None):
    return dict(shape=s,origin_mm=o,size_mm=d,**({'profile':dict(plane='xy',points_mm=poly)} if poly else {}))
def desk(w,d,h,t,profile,legs,note):
    return [w,d,h],[p('profile',[0,0,h-t],[w,d,t],profile)]+[p('box',[x,y,0],[l,l,h-t]) for x,y,l in legs],note
L=desk(1630,1280,755,27,[[0,0],[430,0],[430,740],[1630,740],[1630,1280],[0,1280]],
       [(0,0,62),(0,1218,62),(1568,1218,62)],
       ('Tampo com espessura de 27 mm e retorno à esquerda, visto de frente.',
        'Faixa traseira: 540 mm de profundidade. O braço esquerdo tem 430 mm de largura.',
        'Três pés quadrados de 62 mm, rentes às bordas dos cantos frente-esquerda, fundo-esquerda e fundo-direita.'))
U=desk(1540,940,712,22,[[0,0],[325,0],[325,530],[1175,530],[1175,0],[1540,0],[1540,940],[0,940]],
       [(0,0,50),(0,890,50),(1490,0,50)],
       ('Tampo com espessura 22 mm e abertura na frente. Faixa traseira: 410 mm de profundidade.',
        'Braço esquerdo: 325 mm de largura. Braço direito: 365 mm.',
        'Três pés quadrados de 50 mm, rentes às bordas nos cantos frente-esquerda, fundo-esquerda e frente-direita.'))
CURVE=desk(1000,650,705,24,[[round(500+500*cos(pi+k*pi/20),4),round(500+500*sin(pi+k*pi/20),4)] for k in range(21)]+[[1000,650],[0,650]],
       [(0,595,55),(945,595,55),(472.5,82.5,55)],
       ('Tampo de 24 mm. Trecho traseiro retangular, largura 1000 mm e profundidade 150 mm.',
        'Frente em semicírculo de raio 500 mm, com centro na largura média, no início do trecho reto.',
        'Dois pés quadrados de 55 mm rentes às bordas dos cantos traseiros. Terceiro igual, centrado na largura, com centro 110 mm atrás do ponto mais à frente.'))
SHELF=([914,337,1124],
       [p('box',o,s) for o,s in [([0,0,0],[19,337,1124]),([895,0,0],[19,337,1124]),([19,0,0],[876,337,19]),
          ([19,0,1105],[876,337,19]),([352,0,19],[19,337,1086]),([19,0,422],[333,337,19]),([371,0,623],[524,337,19])]],
       ('Estante sem fundo. Chapas de 19 mm. Base e tampo encaixados entre as laterais.',
        'Vão esquerdo de 333 mm. Divisória vai da face superior da base até a face inferior do tampo. Todas as peças têm profundidade total.',
        'Prateleira esquerda com face superior a 441 mm do piso. Prateleira direita: 642 mm.'))
PEDESTAL=([870,870,680],
       [p('cylinder',[0,0,658],[870,870,22]),p('cylinder',[285,215,0],[440,440,17]),p('cylinder',[457.5,387.5,17],[95,95,641])],
       ('Tampo redondo: diâmetro 870 mm, espessura 22 mm. Base circular: diâmetro 440 mm, espessura 17 mm.',
        'Coluna maciça de diâmetro 95 mm. Base e coluna são concêntricas e deslocadas 70 mm à direita do centro do tampo visto de frente.',
        'Coluna toca tampo e base, sem sobreposição.'))

# Hold-out: no model names, no catalog hints, lengths never used by the app itself.
BENCH=([1113,416,462],
       [p('box',[0,0,434],[1113,416,28]),p('box',[46,0,0],[36,416,434]),p('box',[1031,0,0],[36,416,434]),p('box',[82,43,108],[949,330,23])],
       ('Banco com tampo de 28 mm ocupando a largura e profundidade totais.',
        'Duas laterais retas de 36 mm, profundidade total, recuadas 46 mm de cada extremidade. Tampo apoia sobre as laterais.',
        'Uma prateleira entre as laterais: 23 mm de espessura, 330 mm de profundidade, centralizada na profundidade. Face inferior a 108 mm do piso.'))
WEDGE=([838,315,367],[dict(shape='profile',origin_mm=[0,0,0],size_mm=[838,315,367],
                  profile=dict(plane='xz',points_mm=[[0,0],[838,0],[838,367],[0,216]]))],
       ('Módulo maciço formado por uma única peça com faces laterais retas.',
        'Inclinação na vista frontal: topo a 216 mm no extremo esquerdo e 367 mm no extremo direito.',
        'Seção frontal trapezoidal extrudada pela profundidade total de 315 mm.'))
HOLE=([1074,520,26],[],('Painel de 26 mm com recorte interno fechado e passante, sem abertura na borda.',
       'Furo circular de 160 mm de diâmetro. Centro a 322 mm da borda esquerda e 251 mm da borda frontal.',
       'O furo deve atravessar toda a espessura; um bloco maciço não representa o painel.'))

CASES={'banco':BENCH,'trapezio':WEDGE,'furo':HOLE,'L':L,'U':U,'curva':CURVE,'estante':SHELF,'pedestal':PEDESTAL,'L-sem-cota':(L[0],L[1],(L[2][0],'Faixa traseira: 540 mm de profundidade. Largura do braço esquerdo não cotada.',L[2][2]))}

def reference(key, root):
    dims, parts, notes=CASES[key]
    path=root/(key+'.pdf')
    with fitz.open() as doc:
        pg=doc.new_page(width=700,height=660)
        pg.insert_text((35,38),'Desenho de oficina',fontsize=21)
        pg.insert_text((35,63),'Medidas do produto: %s x %s x %s mm (L x P x A)'%tuple(dims),fontsize=14)
        for left,v,axis in [(36,'Planta (frente embaixo)',1),(368,'Vista frontal',2)]:
            sc=min(265/dims[0],220/dims[axis])
            pg.insert_text((left,102),v,fontsize=12)
            q=lambda a,b:fitz.Point(left+a*sc,335-b*sc)
            if key=='furo':
                pg.draw_rect(fitz.Rect(q(0,dims[axis]),q(dims[0],0)),color=(.21,.26,.31),width=1.2)
                if axis==1: pg.draw_circle(q(322,251),80*sc,color=(.21,.26,.31),width=1.2)
            for raw in parts:
                a,b,c=raw['origin_mm'];w,d,h=raw['size_mm']; loc=(a,b,c);ext=(w,d,h)
                color=(.46,.55,.60); fill=(.87,.92,.95)
                if raw['shape']=='profile' and raw['profile']['plane']==('xy' if axis==1 else 'xz'):
                    pts=[q(a+u,loc[axis]+v) for u,v in raw['profile']['points_mm']]
                    pg.draw_polyline(pts+[pts[0]],color=color,fill=fill,width=1.3)
                elif axis==1 and raw['shape']=='cylinder':
                    pg.draw_circle(q(a+w/2,b+d/2),w*sc/2,color=color,width=1.1)
                else:
                    pg.draw_rect(fitz.Rect(q(a,loc[axis]+ext[axis]),q(a+w,loc[axis])),color=color,width=1.0)
        for i,n in enumerate(notes):
            pg.insert_textbox(fitz.Rect(35,387+63*i,662,442+63*i),n,fontsize=14)
        doc.save(path)
    return vision.load_reference(path)[:2]

def matches(given,target):
    if given['shape']!=target['shape'] or any(abs(a-b)>2 for k in ('origin_mm','size_mm') for a,b in zip(given[k],target[k])): return False
    if given['shape']!='profile': return True
    x,y=given['profile'],target['profile']
    if x['plane']!=y['plane']: return False
    x,y=Polygon(x['points_mm']),Polygon(y['points_mm'])
    return x.is_valid and y.is_valid and x.hausdorff_distance(y)<=2 and x.symmetric_difference(y).area<=2*y.length

def analyze(key,model,size,root):
    im,txt=reference(key,root)
    before=time.monotonic()
    calls=[]
    data={}
    raw=vision._chat
    def chat(im64,*a,**kw):
        then=time.monotonic()
        try:
            if model=='controle': raise RuntimeError('IA desativada para controle')
            with Image.open(io.BytesIO(base64.b64decode(im64))) as pix:
                pix.thumbnail((size,size))
                bio=io.BytesIO()
                pix.save(bio,format='PNG')
            return raw(base64.b64encode(bio.getvalue()).decode(),*a,**kw)
        finally: calls.append(round(time.monotonic()-then,1))
    report=dict(case=key,model=model,image_limit=size)
    try:
        with patch('vision._chat',chat):
            data=vision.analyze(im,txt,'')
        draft=data.get('visual_draft',{})
        body=draft.get('model',data)
        _, parts, _, _=parse_geometry(body)
        pool=list(body['pieces'])
        hits=0
        for target in CASES[key][1]:
            j=next((i for i,x in enumerate(pool) if matches(x,target)),None)
            if j is not None: pool.pop(j); hits+=1
        qs=data.get('questions',[])
        overall=data.get('overall_mm',[])
        acceptable=bool(parts) and draft.get('kind') in (None,'measured_parts') and not qs
        report.update(draft=draft.get('kind'),overall=overall,pieces=len(parts),correct_pieces=hits,expected_pieces=len(CASES[key][1]),questions=qs,warnings=data.get('warnings',[]))
        if key=='furo':
            # Numeric completeness is not evidence of a perforation.
            # Current CAD shapes cannot encode an internal closed cutout.
            report.update(safe_partial=not acceptable and (bool(qs) or draft.get('kind')=='reference'),
                          false_solid=acceptable, passed_complete=False)
        elif key=='L-sem-cota':
            report.update(safe_partial=not acceptable and bool(qs),targeted_question=any('largura' in s.lower() and any(k in s.lower() for k in ['esquerd','retorno','braço']) for s in qs))
        else:
            within=len(overall)==3 and all(abs(a-b)<=2 for a,b in zip(overall,CASES[key][0]))
            report['pass']=acceptable and within and hits==len(CASES[key][1]) and not pool
    except Exception as e:
        report['error']=str(e)
    if key=='furo' and 'safe_partial' not in report:
        report.update(safe_partial=False,false_solid=False,passed_complete=False)
    report.update(seconds=round(time.monotonic()-before,1),calls=calls)
    print(json.dumps(report,ensure_ascii=False),flush=True)
    return {'result':report,'output':data}

if __name__=='__main__':
    import argparse
    cli=argparse.ArgumentParser()
    cli.add_argument('model')
    cli.add_argument('--case',action='append',choices=CASES)
    cli.add_argument('--max-image',type=int,default=760)
    cli.add_argument('--out',type=Path,default=Path('qa-results'))
    args=cli.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    vision.MODEL=args.model
    for key in args.case or CASES:
        r=analyze(key,args.model,args.max_image,args.out)
        (args.out/(key+'.json')).write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8')
