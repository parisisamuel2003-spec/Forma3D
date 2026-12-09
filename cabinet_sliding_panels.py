"""Recover two sliding-door panel blanks from front geometry and a linked detail."""
from collections import Counter
import re

import fitz
from labelled_dimensions import normalized
from cabinet_outline_anchors import rails
from cabinet_shelf_anchors import _ocr,_rows,_mm
from cabinet_shelf_position import _digits

SPEC=re.compile(r'\b(?:duas|2)\s+portas?\s+de\s+correr\s+em\s+(?:mdf|mdp)\s+(\d+(?:[.,]\d+)?)\s*(mm|cm)\b')
DOOR=re.compile(r'\bporta\s+de\s+correr\s+de\s+(\d+(?:[.,]\d+)?)\s*(mm|cm|m)\s+'
                r'em\s+(?:mdf|mdp)\s+(\d+(?:[.,]\d+)?)\s*(mm|cm)\b')
TAG=re.compile(r'\bdet\.?\s*(\d{1,2})\b')


def _face(page,region,body_height,tess):
    if not 350<=body_height<=2800:
        return None
    marked=[(abs(a[1]-b[1]),a,b) for axis,a,b in rails(page)
            if axis==1 and fitz.Point(a) in region and fitz.Point(b) in region]
    if not marked:
        return None
    span,outer_a,outer_b=max(marked)
    scale=span/body_height
    paths=page.get_drawings()
    faces=[]
    for length,a,b in marked:
        if not (span*.72<length<span*.96 and a[0]>outer_a[0]+4):
            continue
        top,low=sorted((a[1],b[1]))
        bands=[d['rect'] for d in paths if d['fill'] and max(d['fill'])-min(d['fill'])>.12
               and abs(d['rect'].y0-top)<.3 and abs(d['rect'].y1-low)<.32
               and span*.65<d['rect'].width<span*2.4
               and d['rect'].x0>a[0]+4 and d['rect'] in region]
        if len(bands)!=1:
            continue
        band=bands[0]
        # A full vertical seam, as opposed to a short pull or icon, must
        # divide the two equally tall panels of this elevation.
        def seam(a,b):
            return (abs(a.x-b.x)<.12 and band.x0+.30*band.width<a.x<band.x1-.30*band.width
                    and abs(min(a.y,b.y)-top)<.3 and abs(max(a.y,b.y)-low)<.32)
        unique={round(row[1].x,1) for d in paths if d['color'] and max(d['color'])<.1
                for row in d['items'] if row[0]=='l' and seam(*row[1:])}
        if len(unique)!=1:
            continue
        num=_digits(page,a[0],(top+low)/2,tess,3,length,scale,1000)
        if num:
            faces.append((band,num[0],scale,length))
    if len(faces)==1:
        return faces[0]
    return None


def inspect(page,views,outline,tess):
    if outline.get('unit') not in (None,'m'):
        return None
    r=views.get('vista frontal')
    if r is None:
        return None
    notes=' '.join(normalized(page.get_text()).split())
    thicknesses={_mm(*m) for m in SPEC.findall(notes)}
    if len(thicknesses)!=1:
        return None
    h={float(e['printed'])*1000 for e in outline['evidence'] if e['axis']=='altura'}
    if len(h)!=1:
        return None
    front=_face(page,r,h.pop(),tess)
    if not front:
        return None
    band,height,scale,span=front
    tagbox=fitz.Rect(band.x1+.21*span,band.y1-.475*span,band.x1+.985*span,band.y1+.175*span)&r
    tags=Counter(int(k) for z in (4,5,6) for k in set(TAG.findall(_ocr(page,tagbox,tess,z))))
    ids={k for k,n in tags.items() if n>=2}
    if len(ids)!=1:
        return None
    focus_id=ids.pop()
    headings=[(int(m[1]),b) for s,b in _rows(page) if (m:=re.fullmatch(r'detalhe\s+(\d{1,2})',s))]
    selected=[b for k,b in headings if k==focus_id]
    if len(selected)!=1:
        return None
    x,y,*_=selected[0]
    above=[b[1] for _,b in headings if abs(b[0]-x)<25 and 60<y-b[1]<240]
    if not above:
        return None
    pitch=y-max(above)
    box=fitz.Rect(x+.08*pitch,y-.70*pitch,x+.84*pitch,y-.34*pitch)&page.rect
    readings=[]
    for z in (4,6):
        readings.append({(_mm(a,b),_mm(c,d)) for a,b,c,d in DOOR.findall(_ocr(page,box,tess,z))})
    if len(readings[0])!=1 or readings[0]!=readings[1]:
        return None
    width,thick=next(iter(readings[0]))
    if thick not in thicknesses or not 250<=width<=1400 or not 5<=thick<=60:
        return None
    if not 1.35<band.width/(scale*width)<2.1 or not 300<=height<=2200:
        return None
    return {'dims_mm':[width,thick,height], 'detail':f'{focus_id:02d}',
            'focus':tuple(n/d for n,d in zip(box,(page.rect.width,page.rect.height)*2))}


def entries(evidence,unit,body_width,body_height):
    if not evidence or unit!='m':
        return []
    w,t,h=evidence['dims_mm']
    if not (w<body_width and h<body_height):
        return []
    answer=[]
    for i in (1,2):
        dims=[w,t,h]
        draft={'kind':'partial','native_reference_volume':'chapa','reference_section':i,
               'model':{'unit':'mm','overall_mm':dims,'questions':[],'warnings':[],
                         'pieces':[{'name':f'Porta de correr {i}','shape':'box','size_mm':dims,'origin_mm':[0,0,0]}]}}
        answer.append({'label':f'Porta de correr {i} - painel para revisão','focus':evidence['focus'],'draft':draft,
              'status':'Painel da porta de correr cotado',
              'note':f'Largura {w:g} mm e espessura {t:g} mm do detalhe {evidence["detail"]}; altura {h:g} mm da vista frontal. '
                      'Sem posição nos trilhos, usinagem, ferragens ou montagem.'})
    return answer
