"""Geometry in millimetres; x width, y depth, z height; front at y=0."""
from dataclasses import dataclass, asdict
from pathlib import Path
import math, json, csv, struct, xml.etree.ElementTree as ET
from profile_geometry import Profile, read_profile

TYPES=['painel','estante','gaveteiro','armario','mesa','bancada']
@dataclass
class Spec:
    tipo:str='estante'
    largura:float=125
    altura:float=215
    profundidade:float=55
    espessura:float=3
    prateleiras:int=4
    colunas:int=1
    gavetas:int=0
    portas:int=0
    fundo:bool=True
    material:str='MDF branco'
    def validate(self):
        if self.tipo not in TYPES: raise ValueError('Tipo não suportado nesta versão.')
        for n in ('largura','altura','profundidade','espessura'):
            v=getattr(self,n)
            if not math.isfinite(v) or not 0<v<=1500: raise ValueError(f'{n}: medida inválida.')
        if not 0.3<=self.espessura<=10: raise ValueError('Espessura da chapa: use de 0,3 a 10 cm nesta versão.')
        for n in ('prateleiras','colunas','gavetas','portas'):
            v=getattr(self,n)
            if not isinstance(v,int) or not 0<=v<=30: raise ValueError(f'{n}: use inteiro de 0 a 30.')
        if self.colunas<1: raise ValueError('Informe pelo menos uma coluna.')
        if self.tipo=='painel':
            if abs(self.profundidade-self.espessura)>0.00001: raise ValueError('Painel: profundidade deve ser igual à espessura.')
            return
        if min(self.largura,self.altura,self.profundidade)<=2*self.espessura: raise ValueError('Dimensões insuficientes para a espessura.')
        if self.tipo in ('armario','estante','gaveteiro'):
            if self.tipo!='gaveteiro' and self.gavetas: raise ValueError('Gavetas mistas ainda não são suportadas. Use gaveteiro.')
            if self.tipo=='gaveteiro':
                if self.gavetas<1 or self.gavetas%self.colunas: raise ValueError('Gaveteiro: gavetas devem ser divisíveis pelo número de colunas.')
                if self.prateleiras or self.portas: raise ValueError('Gaveteiro: zere portas e prateleiras.')
            if self.portas and self.portas%self.colunas: raise ValueError('Portas devem ser divisíveis pelo número de colunas.')
            if self.tipo!='gaveteiro' and self.prateleiras*self.espessura>=self.altura-2*self.espessura: raise ValueError('Prateleiras não cabem na altura.')
        elif self.gavetas or self.portas or self.prateleiras: raise ValueError('Mesa/bancada simples: zere portas, gavetas e prateleiras.')

FACES=((3,2,1,0),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7),(4,5,6,7))
@dataclass
class Part:
    name:str
    xyz:tuple
    size:tuple
    color:tuple
    shape:str='box'
    profile:Profile|None=None
    @property
    def faces(self):
        if self.shape=='box': return FACES
        if self.shape=='profile': return self.profile.faces
        return [tuple(range(47,-1,-1)),tuple(range(48,96))]+[(i,(i+1)%48,(i+1)%48+48,i+48) for i in range(48)]
    @property
    def render_faces(self):
        if self.shape!='profile': return self.faces
        n=len(self.profile.points_mm)
        faces=[tuple(range(n-1,-1,-1)),tuple(range(n,2*n))]+[(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
        return [tuple(reversed(f)) for f in faces] if self.profile.plane=='xz' else faces
    @property
    def points(self):
        if self.shape=='profile': return self.profile.vertices(self.xyz,self.size)
        x,y,z=self.xyz; w,d,h=self.size
        if self.shape=='cylinder': return [(x+w/2+w/2*math.cos(i*2*math.pi/48),y+d/2+d/2*math.sin(i*2*math.pi/48),z+dz) for dz in (0,h) for i in range(48)]
        return [(x,y,z),(x+w,y,z),(x+w,y+d,z),(x,y+d,z),(x,y,z+h),(x+w,y,z+h),(x+w,y+d,z+h),(x,y+d,z+h)]

def parse_geometry(data):
    """Validate structured CAD pieces, without inventing absent dimensions."""
    if not isinstance(data,dict) or data.get('unit')!='mm': raise ValueError('Unidade mm obrigatória.')
    for k in ('questions','warnings'):
        if not isinstance(data.get(k),list) or any(not isinstance(v,str) for v in data[k]): raise ValueError('Resposta da IA inválida.')
    if data['questions']: return None,[],data['questions'],data['warnings']
    def vec(v,positive=False):
        if not isinstance(v,(tuple,list)) or len(v)!=3 or any(isinstance(n,bool) or not isinstance(n,(int,float)) or not math.isfinite(n) or abs(n)>15000 or (positive and n<=0) for n in v): raise ValueError('Cota ou posição inválida.')
        return tuple(float(n) for n in v)
    raw=data.get('pieces')
    if not isinstance(raw,list) or not 1<=len(raw)<=250: raise ValueError('Modelo precisa de 1 a 250 peças.')
    parts=[]; names=set()
    for item in raw:
        if not isinstance(item,dict): raise ValueError('Peça inválida.')
        name=item.get('name'); shape=item.get('shape')
        if not isinstance(name,str) or not name.strip() or len(name)>100 or name.casefold() in names or shape not in ('box','cylinder','profile'): raise ValueError('Nome duplicado ou geometria não suportada.')
        names.add(name.casefold()); o=vec(item.get('origin_mm')); sz=vec(item.get('size_mm'),True)
        if shape=='cylinder' and abs(sz[0]-sz[1])>0.01: raise ValueError('Cilindro exige diâmetros iguais.')
        profile=read_profile(item.get('profile'),sz) if shape=='profile' else None
        parts.append(Part(name,o,sz,(220,220,216),shape,profile))
    lo=[min(p.xyz[i] for p in parts) for i in range(3)]
    bounds=[max(p.xyz[i]+p.size[i] for p in parts)-lo[i] for i in range(3)]
    overall=vec(data.get('overall_mm'),True)
    differences=[f'{axis}: declarado {expected:g} mm, gerado {actual:g} mm (diferença {actual-expected:+g} mm)' for axis,actual,expected in zip(('largura','profundidade','altura'),bounds,overall) if abs(actual-expected)>0.5]
    if differences: raise ValueError('Geometria não corresponde às cotas gerais declaradas. '+'; '.join(differences))
    for p in parts: p.xyz=tuple(p.xyz[i]-lo[i] for i in range(3))
    w,d,h=bounds
    spec=Spec(tipo='personalizado',largura=w/10,altura=h/10,profundidade=d/10,espessura=0,prateleiras=0,material='Peças individuais')
    return spec,parts,[],data['warnings']

def geometry_json(s,parts):
    return {'unit':'mm','overall_mm':[s.largura*10,s.profundidade*10,s.altura*10],'questions':[],'warnings':[],'pieces':[{'name':p.name,'shape':p.shape,'origin_mm':p.xyz,'size_mm':p.size,**({'profile':p.profile.to_data()} if p.profile else {})} for p in parts]}

def build(s):
    s.validate(); W,H,D,T=[getattr(s,n)*10 for n in ('largura','altura','profundidade','espessura')]
    colors={'MDF branco':(238,238,232),'MDF grafite':(75,79,84),'Madeira':(174,135,96),'MDF cinza':(155,160,165)}
    c=colors.get(s.material,(220,220,216)); p=[]
    def add(n,x,y,z,w,d,h,col=c):
        if min(w,d,h)<=0: raise ValueError('Peça sem espaço: '+n)
        if min(x,y,z)<-1e-6 or x+w>W+1e-6 or y+d>D+1e-6 or z+h>H+1e-6: raise ValueError('Peça fora dos limites: '+n)
        p.append(Part(n,(x,y,z),(w,d,h),col))
    if s.tipo=='painel': add('Painel',0,0,0,W,D,H); return p
    if s.tipo in ('mesa','bancada'):
        add('Tampo',0,0,H-T,W,D,T)
        for x in (0,W-T): add('Lateral',x,0,0,T,D,H-T)
        return p
    front=T+2 if (s.portas or s.gavetas) else 0; back=T if s.fundo else 0; depth=D-front-back
    add('Lateral esquerda',0,front,0,T,D-front,H); add('Lateral direita',W-T,front,0,T,D-front,H)
    add('Base',T,front,0,W-2*T,D-front,T); add('Tampo',T,front,H-T,W-2*T,D-front,T)
    if s.fundo: add('Fundo',T,D-back,T,W-2*T,back,H-2*T)
    cw=(W-(s.colunas+1)*T)/s.colunas; ih=H-2*T
    if cw<=0 or depth<=0: raise ValueError('Colunas ou profundidade incompatíveis.')
    for i in range(s.colunas):
        x=T+i*(cw+T)
        if i: add(f'Divisória {i}',x-T,front,T,T,depth,ih)
        if s.tipo=='gaveteiro':
            rows=s.gavetas//s.colunas; rh=H/rows
            dw=cw-6; dh=min(rh-8,ih/rows-5); dt=min(T,12); dd=depth-8
            if min(dw-2*dt,dh-dt,dd-2*dt)<=0: raise ValueError('Gavetas pequenas demais.')
            for j in range(rows):
                z=T+j*ih/rows+2; xx=x+3; yy=front+3
                pre=f'Gaveta {i*rows+j+1}'
                add(pre+' frente',i*W/s.colunas+2,0,j*rh+2,W/s.colunas-4,T,rh-4)
                add(pre+' base',xx,yy,z,dw,dd,dt)
                for a in (0,dw-dt): add(pre+' lado',xx+a,yy,z+dt,dt,dd,dh-dt)
                for a in (0,dd-dt): add(pre+' travessa',xx+dt,yy+a,z+dt,dw-2*dt,dt,dh-dt)
        else:
            gap=(ih-s.prateleiras*T)/(s.prateleiras+1)
            for j in range(s.prateleiras): add(f'Prateleira {i+1}.{j+1}',x,front,T+gap+(gap+T)*j,cw,depth,T)
    if s.portas:
        pw=W/s.portas
        for i in range(s.portas): add(f'Porta {i+1}',i*pw+2,0,2,pw-4,T,H-4)
    return p

def dimensions(s):
    w,h,d=s.largura*10,s.altura*10,s.profundidade*10; a=max(w,h,d)*.08
    return [((0,0,0),(w,0,0),(0,-a,0),s.largura),((0,0,0),(0,0,h),(-a,0,0),s.altura),((w,0,0),(w,d,0),(a,0,0),s.profundidade)]

def skp(s,parts,path,modern=True,*,camera_origin_mm=None,show_dimensions=True):
    from openskp import create,create_vff
    b=create_vff() if modern else create()
    if not modern: b.set_document_options(length_unit=3,length_precision=2)
    mats={c:b.add_material('MDF_%02x%02x%02x'%c,c) for c in set(p.color for p in parts)}
    layer=b.add_layer('Cotas - cm'); defs=[]
    for i,p in enumerate(parts):
        origin=tuple(v/25.4 for v in p.xyz)
        pts=[tuple((v-p.xyz[j])/25.4 for j,v in enumerate(pt)) for pt in p.points]
        with b.add_component_definition(f'{i+1:03d} {p.name}') as obj:
            faces=p.faces
            if p.profile:
                # SKP supports a single planar face with a simple concave boundary.
                # Use only boundary edges in the caps; STL/DXF keep the triangle mesh.
                n=len(p.profile.points_mm)
                faces=[tuple(reversed(range(n))),tuple(range(n,2*n))]
                faces.extend((i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n))
                if p.profile.plane=='xz':
                    faces=[tuple(reversed(f)) for f in faces]
            for f in faces: obj.add_face([pts[k] for k in f],material=mats[p.color])
        defs.append((obj,origin))
    for obj,o in defs: b.add_instance(obj,translation=o)
    def inc(p): return tuple(v/25.4 for v in p)
    if show_dimensions:
        for a,c,v,val in dimensions(s): b.add_dimension(inc(a),inc(c),offset_vector=inc(v),layer=layer,text=f'{val:g} cm' if modern else '')
    if modern:
        t=(s.largura*5/25.4,s.profundidade*5/25.4,s.altura*5/25.4); r=max(t)*2
        if camera_origin_mm is not None: t=tuple(a+b/25.4 for a,b in zip(t,camera_origin_mm))
        b.set_camera((t[0]+r*1.4,t[1]-r*2.5,t[2]+r*1.3),t,up=(0,0,1),perspective=True,fov=35)
    b.save(str(path))

def dxf(s,parts,path,flat=False,faces=False):
    import ezdxf
    doc=ezdxf.new('R2010'); doc.units=4; m=doc.modelspace()
    for name in ('Estrutura','Portas','Gavetas','Cotas'): doc.layers.new(name)
    for index,p in enumerate(parts,1):
        layer='Portas' if p.name.startswith('Porta') else 'Gavetas' if p.name.startswith('Gaveta') else 'Estrutura'
        if not flat:
            if faces:
                entities=[]
                for q in p.faces:
                    if len(q)==4: entities.append(m.add_3dface([p.points[i] for i in q],dxfattribs={'layer':layer}))
                    else:
                        for j in range(1,len(q)-1):
                            entities.append(m.add_3dface([p.points[i] for i in (q[0],q[j],q[j+1])],dxfattribs={'layer':layer}))
                doc.groups.new(f'FORMA3D_P{index:04d}',description=p.name).set_data(entities)
            else:
                mesh=m.add_mesh(dxfattribs={'layer':layer}); mesh.vertices=p.points; mesh.faces=p.faces
        else:
            x,y,z=p.xyz; w,d,h=p.size; off=s.largura*10+200
            for plane,a,b,c,e in [('xz',x,z,w,h),('yz',off+y,z,d,h),('xy',x,-s.profundidade*10-250+y,w,d)]:
                outline=([(a+u,b+v) for u,v in p.profile.points_mm] if p.profile and p.profile.plane==plane
                         else [(a,b),(a+c,b),(a+c,b+e),(a,b+e)])
                m.add_lwpolyline(outline,close=True,dxfattribs={'layer':layer})
    if flat:
        W,H,D=s.largura*10,s.altura*10,s.profundidade*10; off=W+200
        for base,p1,p2,angle in [((0,-70),(0,0),(W,0),0),((-70,0),(0,0),(0,H),90),((off,-70),(off,0),(off+D,0),0)]:
            m.add_linear_dim(base=base,p1=p1,p2=p2,angle=angle,override={'dimlfac':.1,'dimpost':'<> cm','dimtxt':20,'dimasz':12},dxfattribs={'layer':'Cotas'}).render()
    doc.saveas(path)

def stl(parts,path):
    with open(path,'wb') as f:
        f.write(b'Forma3D mm'.ljust(80,b'\0')); f.write(struct.pack('<I',sum(len(q)-2 for p in parts for q in p.faces)))
        for p in parts:
            for q in p.faces:
                for ids in ((q[0],q[j],q[j+1]) for j in range(1,len(q)-1)):
                    pts=[p.points[i] for i in ids]; a,b,c=pts; u=[b[i]-a[i] for i in range(3)]; v=[c[i]-a[i] for i in range(3)]; n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]]; l=math.sqrt(sum(k*k for k in n)); f.write(struct.pack('<12fH',*(k/l for k in n),*a,*b,*c,0))

def cutlist(parts,path):
    if any(p.shape=='profile' for p in parts):
        raise ValueError('CSV retangular não representa perfis recortados. Use DXF 2D.')
    with open(path,'w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f,delimiter=';'); w.writerow(['Peça','X (mm)','Y (mm)','Z (mm)']); w.writerows((p.name,*[round(v,2) for v in p.size]) for p in parts)
