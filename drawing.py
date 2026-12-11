from engine import FACES

def _is_front_face(name):
    name=name.casefold().strip().removeprefix('revisao nao fabricar - ')
    words=name.split()
    return bool(words and (words[0]=='porta' or words[-1]=='frente' or words==['frente','decorativa']))

def shapes(parts, yaw=.65, pitch=.38, hide=False):
    import math
    c,s=math.cos(yaw),math.sin(yaw); cp,sp=math.cos(pitch),math.sin(pitch)
    def proj(p):
        x,y,z=p; u=c*x+s*y; v=-s*x+c*y
        return u,cp*z+sp*v,cp*v-sp*z
    parts=[p for p in parts if not(hide and _is_front_face(p.name))]
    view=(s*cp,-c*cp,sp); deps=[set() for _ in parts]
    for i,a in enumerate(parts):
        for j in range(i+1,len(parts)):
            b=parts[j]; rel=set()
            for k in range(3):
                if abs(view[k])<1e-8: continue
                if a.xyz[k]+a.size[k]<=b.xyz[k]+1e-7: rel.add(1 if view[k]>0 else -1)
                elif b.xyz[k]+b.size[k]<=a.xyz[k]+1e-7: rel.add(-1 if view[k]>0 else 1)
            if rel=={1}:deps[j].add(i)
            elif rel=={-1}:deps[i].add(j)
    order=[]; remaining=set(range(len(parts)))
    while remaining:
        ready=[i for i in remaining if not(deps[i]&remaining)] or list(remaining)
        i=max(ready,key=lambda j:proj(tuple(parts[j].xyz[k]+parts[j].size[k]/2 for k in range(3)))[2]); remaining.remove(i);order.append(i)
    out=[]
    for k in order:
        p=parts[k];pts=[proj(q) for q in p.points]
        for i,f in enumerate(p.render_faces):
            poly=[pts[k] for k in f]; area=sum(poly[j][0]*poly[(j+1)%len(poly)][1]-poly[(j+1)%len(poly)][0]*poly[j][1] for j in range(len(poly)))
            if area<=1e-7: continue
            factor=[.8,.95,.78,.82,.9,1][i%6]
            out.append((sum(q[2] for q in poly)/len(poly),[(q[0],q[1]) for q in poly],tuple(int(v*factor) for v in p.color)))
    return out

def fit(sh,x,y,w,h):
    if not sh: return lambda a,b:(x+w/2,y+h/2)
    pts=[p for _,poly,_ in sh for p in poly]; lo=[min(p[i] for p in pts) for i in (0,1)]; hi=[max(p[i] for p in pts) for i in (0,1)]
    sc=min(w/max(hi[0]-lo[0],1),h/max(hi[1]-lo[1],1)); return lambda a,b:(x+w/2+(a-(lo[0]+hi[0])/2)*sc,y+h/2+(b-(lo[1]+hi[1])/2)*sc)

def pdf(s,parts,path,name,*,review_only=False):
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A3,landscape
    W,H=landscape(A3); cv=canvas.Canvas(str(path),pagesize=(W,H)); cv.setTitle(name)
    thickness=f'Chapa {s.espessura:g} cm' if s.tipo!='personalizado' and s.espessura>0 else 'Espessuras por peça'
    cv.setFont('Helvetica-Bold',23); cv.drawString(36,H-45,'FORMA3D / '+name[:65]); cv.setFont('Helvetica',11); cv.drawString(36,H-65,f'{s.tipo.capitalize()}   |   L {s.largura:g} cm   A {s.altura:g} cm   P {s.profundidade:g} cm   |   {s.material}   |   {thickness}')
    vw=(W-100)/3; vh=(H-145)/2
    for i,(label,yaw,pitch,hide) in enumerate([('Isométrica',.65,.38,False),('Frontal',0,0,False),('Lateral',1.57079632679,0,False),('Superior',0,1.57079632679,False),('Interna',.65,.38,True),('Posterior',3.14159265359,0,False)]):
        x=36+(i%3)*(vw+14); y=H-85-(i//3+1)*vh; sh=shapes(parts,yaw,pitch,hide); tr=fit(sh,x+12,y+42,vw-60,vh-84)
        cv.setStrokeColorRGB(.83,.85,.87); cv.line(x,y+12,x+vw,y+12); cv.setFont('Helvetica-Bold',10); cv.setFillColorRGB(.15,.17,.2); cv.drawString(x,y+1,label)
        for _,poly,col in sh:
            pp=cv.beginPath(); pp.moveTo(*tr(*poly[0])); [pp.lineTo(*tr(*q)) for q in poly[1:]]; pp.close(); cv.setFillColorRGB(*(v/255 for v in col)); cv.setStrokeColorRGB(.32,.35,.38); cv.setLineWidth(.45); cv.drawPath(pp,fill=1,stroke=1)
        if i in (1,2,3):
            if not sh: continue
            pts=[q for _,poly,_ in sh for q in poly]; a=min(q[0] for q in pts); b=max(q[0] for q in pts); c=min(q[1] for q in pts); d=max(q[1] for q in pts); x0,y0=tr(a,c); x1,y1=tr(b,d); cv.setStrokeColorRGB(.25,.30,.35); cv.setFillColorRGB(.15,.17,.2); cv.setLineWidth(.6); cv.setFont('Helvetica',10)
            for xx in (x0,x1): cv.line(xx,y0-3,xx,y0-17)
            cv.line(x0,y0-12,x1,y0-12); cv.drawCentredString((x0+x1)/2,y0-24,f'{(s.profundidade if i==2 else s.largura):g} cm')
            for yy in (y0,y1): cv.line(x0-3,yy,x0-17,yy)
            cv.line(x0-12,y0,x0-12,y1); cv.saveState(); cv.translate(x0-17,(y0+y1)/2); cv.rotate(90); cv.drawCentredString(0,0,f'{(s.profundidade if i==3 else s.altura):g} cm'); cv.restoreState()
    cv.setFont('Helvetica-Bold' if review_only else 'Helvetica',9)
    cv.setFillColorRGB(*((.52,.24,.12) if review_only else (.15,.17,.2)))
    footer=('SOMENTE REVISÃO. NÃO USAR PARA FABRICAÇÃO. Cotas gerais em cm.' if review_only else
            'Estudo paramétrico - medidas em cm. Conferir componentes, ferragens e dimensões internas antes da fabricação.')
    cv.drawString(36,25,footer); cv.drawRightString(W-36,25,'01 / Vistas'); cv.save()
