"""Controle digital: não substitui fotos reais nem verifica SKP."""
import json, re, tempfile, time
import sys
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
import pymupdf as f
FIXTURES = Path(__file__).resolve().parent
sys.path.insert(0, str(FIXTURES.parents[1]))
from vision import load_reference, analyze, offline_ocr
def render(i,svg,root):
    el=ET.fromstring(svg)
    with f.open() as d:
        p=d.new_page(width=940,height=560)
        p.insert_text((42,24),i+" - Painel retangular",fontsize=15)
        for e in el.iter():
            t=e.tag.rsplit('}',1)[-1]
            a=e.attrib
            if t=='line':
                x,y,u,v=(float(a[k]) for k in ('x1','y1','x2','y2'))
                p.draw_line((x,y),(u,v),width=1)
                if 'marker-start' in a:
                    for xx,yy in ((x,y),(u,v)):
                        p.draw_line((xx-4,yy+4),(xx+4,yy-4),width=1)
            elif t=='rect':
                x,y,w,h=(float(a[k]) for k in ('x','y','width','height'))
                p.draw_rect((x,y,x+w,y+h),width=1.5)
            elif t=='text':
                s=e.text; z=15 if 'class' in a else 19
                l=f.get_text_length(s,fontsize=z)/2
                x,y=float(a['x']),float(a['y'])
                rotated='transform' in a
                p.insert_text((x if rotated else x-l,y+l if rotated else y),s,fontsize=z,rotate=90 if rotated else 0)
        pdf=root/(i+'.pdf'); png=root/(i+'.png')
        d.save(pdf); p.get_pixmap(matrix=f.Matrix(1.8,1.8),alpha=False).save(png)
        return pdf,png
html=(FIXTURES/'pranchas.html').read_text(encoding='utf-8')
class ModelNeeded(Exception):pass
with tempfile.TemporaryDirectory(prefix='Forma3D-piloto-digital-') as t:
    root=Path(t)
    for key,svg in re.findall(r'<section id="(P\d+)">.*?(<svg.*?</svg>)',html,re.S):
        for path in render(key,svg,root):
            frame,txt,_=load_reference(path)
            start=time.perf_counter()
            with patch('vision._chat',side_effect=ModelNeeded):
                try: r=analyze(frame,txt,''); result={'points':r.get('overall_mm'),'n':len(r.get('pieces',[])),'questions':r.get('questions')}
                except ModelNeeded: result={'fallback':'modelo necessário'}
            result['ms']=round((time.perf_counter()-start)*1000)
            seen = (txt if txt else offline_ocr(frame)).splitlines()
            result['tokens_numericos_na_leitura'] = [line.strip() for line in seen if re.fullmatch(r'\d{2,5}', line.strip())]
            print(path.name,json.dumps(result,ensure_ascii=False),flush=True)
