"""QA-only: associate native rotated decimal text with two-sided black tick rails."""
from collections import defaultdict
from math import hypot
import re,sys
import fitz

def inspect(page, region):
    segments=[]
    slash=defaultdict(list)
    for path in page.get_drawings():
        if path['color'] is None or max(path['color'])>.1:
            continue
        for item in path['items']:
            if item[0]!='l':continue
            a,b=item[1:]
            if not (a in region and b in region):continue
            dx,dy=b.x-a.x,b.y-a.y
            if abs(dx)<.03 and abs(dy)>10:
                segments.append((a.x,*sorted([a.y,b.y])))
            if 1.3<abs(dx)<6 and .8<abs(dy/dx)<1.2:
                slash[(round(a.x,2),round(a.y,2))].append(dx)
                slash[(round(b.x,2),round(b.y,2))].append(-dx)
    labels=[]
    for block in page.get_text('dict')['blocks']:
        for line in block.get('lines',[]):
            dx,dy=line['dir']
            if abs(dx)>.04 or abs(dy)<.98:continue
            raw=''.join(s['text'] for s in line['spans']).strip()
            if not re.fullmatch(r'[0-9]{1,3}[,.][0-9]{1,3}',raw):continue
            a,b,c,d=line['bbox']
            point=fitz.Point((a+c)/2,(b+d)/2)
            if point in region: labels.append((point,raw))
    accepted=[]
    for x,y0,y1 in sorted(set(segments)):
        if not all((v:=slash.get((round(x,2),round(y,2)),[])) and min(v)<0<max(v) for y in (y0,y1)):continue
        matches=[value for p,value in labels if abs(p.x-x)<14 and abs(p.y-(y1+y0)/2)<2]
        if len(matches)==1:accepted.append((round(x,2),round(y0,2),round(y1,2),matches[0]))
    return accepted

if __name__=='__main__':
    with fitz.open(sys.argv[1]) as d:
        p=d[16]
        front=inspect(p,fitz.Rect(1270,1652,1370,1910))
        cut=inspect(p,fitz.Rect(1460,1652,1510,1904))
        def values(rows):return sorted(r[3] for r in rows)
        assert all(x in values(front) for x in ('0,09','0,12','0,29')),front
        assert values(cut)==['0,08','0,11','0,11','0,27'],cut
        print('Front',front); print('Cut',cut)
        assert values(front)!=values(cut)
        print('QA: read distinct printed dimension chains without pairing or fabrication.')
