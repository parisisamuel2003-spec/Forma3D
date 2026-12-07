"""Synthetic unseen geometry ladder and export oracle for Forma3D.

Not a live VLM benchmark. If a case needs the VLM, count it separately.
"""
import contextlib
import json
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
import fitz
from engine import parse_geometry, skp, dxf
from openskp import SkpFile
import ezdxf
from vision import analyze, load_reference
from profile_geometry import signed_area

W,D,T,L,R,REAR=1846,1008,28,404,509,373
U_POLY=[(0,0),(L,0),(L,D-REAR),(W-R,D-REAR),(W-R,0),(W,0),(W,D),(0,D)]
BASE_U=['Tampo unico em U',f'Largura: {W} mm',f'Profundidade: {D} mm',f'Altura: {T} mm',
        f'Espessura da chapa: {T} mm',f'Faixa traseira: {REAR} mm de profundidade',
        'Abertura na frente',f'Largura do braco esquerdo: {L} mm']
PANEL=['Painel - uma chapa retangular','Largura: 1038 mm','Profundidade: 482 mm','Espessura: 21 mm']
DESK=['Mesa redonda com pedestal central','Diametro do tampo: 1038 mm','Diametro da base: 471 mm',
      'Diametro do pedestal: 162 mm','Espessura do tampo: 24 mm','Espessura da base: 22 mm','Altura total: 741 mm']
L_DATA=['Tampo unico em L','Largura: 1678 mm','Profundidade: 913 mm','Altura: 29 mm',
        'Espessura da chapa: 29 mm','Retorno a direita','Faixa traseira: 388 mm de profundidade',
        'Largura do braco direito: 476 mm']
CURVE=['Tampo semicircular','Raio: 582 mm','Espessura: 24 mm','Furo central de 80 mm']
ASSEMBLY=['Tampo em U com dois tampos','Largura: 2053 mm','Profundidade: 1230 mm','Altura: 760 mm',
          'Faixa traseira: 400 mm de profundidade','Largura do braco esquerdo: 415 mm','Largura do braco direito: 510 mm']
SHELVES=['Estante aberta de uma coluna sem fundo','Largura: 894 mm','Altura: 1710 mm',
         'Profundidade: 381 mm','Espessura das chapas: 19 mm',
         'Prateleiras na profundidade total','Chapas horizontais entre as laterais']+[
             f'Altura da face inferior da prateleira {i}: {z} mm'
             for i,z in enumerate((263,586,925,1280),1)]
TRAPEZOID=['Painel frontal trapezoidal','Base inferior: 980 mm','Base superior: 700 mm',
           'Altura: 606 mm','Deslocamento da base superior: 152 mm','Espessura: 26 mm']

CASES=[
 ('chapa',PANEL,[[1038,482,21]],None),
 ('mesa_composta',DESK,[[471,471,22],[162,162,695],[1038,1038,24]],None),
 ('recorte_L',L_DATA,[[1678,913,29]],None),
 ('recorte_U',BASE_U+[f'Largura do braco direito: {R} mm'],[[W,D,T]],None),
 ('recorte_U_uma_cota',BASE_U+['Largura do braco direito nao cotada'],[[W,D,T]],'direito'),
 ('painel_inclinado',TRAPEZOID,[[980,26,606]],None),
 ('estante_quatro_prateleiras',SHELVES,[[19,381,1710]]*2+[[856,381,19]]*6,None),
 ('recorte_U_dois_modulos',ASSEMBLY,None,None),
 ('curva_com_furo',CURVE,None,None),
]

def draw(path, name, rows):
    with fitz.open() as doc:
        p=doc.new_page(width=660,height=740)
        # Keep overview visible; text contains authoritative engineering sizes.
        if name.startswith('recorte_U'):
            pts=[(85+x/6,61+y/6) for x,y in U_POLY+U_POLY[:1]]
            p.draw_polyline(pts,color=(.1,.2,.35),width=2)
        elif name=='recorte_L':
            pts=[(0,0),(1678-476,0),(1678-476,913-388),(1678,913-388),(1678,913),(0,913),(0,0)]
            p.draw_polyline([(85+x/6,61+y/6) for x,y in pts],color=(.1,.2,.35),width=2)
        elif name=='curva_com_furo':
            p.draw_oval(fitz.Rect(140,75,440,240),color=(.1,.2,.35))
            p.draw_circle((286,145),14,color=(.1,.2,.35))
        elif name=='painel_inclinado':
            p.draw_polyline([(90,225),(425,225),(385,65),(142,65),(90,225)],color=(.1,.2,.35))
        elif name=='estante_quatro_prateleiras':
            p.draw_rect((130,65,320,300),color=(.1,.2,.35))
            for y in (106,155,204,260):
                p.draw_line((130,y),(320,y),color=(.1,.2,.35))
        elif name=='mesa_composta':
            for r in [(120,95,420,165),(248,165,270,240),(185,240,365,275)]:
                p.draw_rect(r,color=(.1,.2,.35))
        else:
            p.draw_rect((90,95,420,240),color=(.1,.2,.35))
        for idx,line in enumerate(rows):
            p.insert_text((65,335+idx*29),line,fontsize=14)
        doc.save(path)

def run(root):
    results=[]
    for name,rows,expected,reply in CASES:
        orig=root/(name+'.pdf');draw(orig,name,rows)
        img,txt,_=load_reference(orig)
        session={}
        start=time.perf_counter()
        row={'case':name}
        with patch('vision._chat',side_effect=RuntimeError('VLM not loaded in this deterministic benchmark')) as remote:
            try:
                result=analyze(img,txt,'',session=session)
                row['initial_questions']=result['questions']
                q=result['questions']
                if reply and len(q)==1 and reply in q[0]:
                    result=analyze(img.copy(),txt,q[0]+f': {R} mm',session=session)
                sp,parts,qs,_=parse_geometry(result)
                row['questions']=qs
                row['kind']=(result.get('visual_draft') or {}).get('kind')
                row['sizes_mm']=[list(p.size) for p in parts]
                complete=bool(parts and not qs and row['kind'] not in ('envelope','estimated','diagram'))
                row['exportable_as_preview']=complete
                if complete:
                    skp(sp,parts,root/(name+'.skp'))
                    dxf(sp,parts,root/(name+'.dxf'),faces=True)
                    row['skp_components']=len(SkpFile.open(root/(name+'.skp')).parse().root.instances)
                    row['dxf_faces']=len(ezdxf.readfile(root/(name+'.dxf')).modelspace().query('3DFACE'))
                    row['profiles']=[{'plane':p.profile.plane,'corners':len(p.profile.points_mm),
                                     'area_mm2':abs(signed_area(p.profile.points_mm))}
                                    for p in parts if p.profile]
                if name=='estante_quatro_prateleiras' and complete:
                    row['shelf_positions_mm']=[p.xyz[2] for p in parts if p.name.startswith('Prateleira')]
                if expected:
                    row['passed']=bool(complete and sorted(row['sizes_mm'])==sorted(expected)
                        and row.get('skp_components')==len(expected) and row.get('dxf_faces',0)>0)
                    if name.startswith('recorte_U'):
                        row['passed']=row['passed'] and row['profiles']==[
                            {'plane':'xy','corners':8,'area_mm2':W*D-(W-L-R)*(D-REAR)}]
                    if name=='recorte_L':
                        row['passed']=row['passed'] and row['profiles']==[
                            {'plane':'xy','corners':6,'area_mm2':1678*913-(1678-476)*(913-388)}]
                    if name=='estante_quatro_prateleiras':
                        row['passed']=row['passed'] and row['shelf_positions_mm']==[263.,586.,925.,1280.]
                    if name=='painel_inclinado':
                        row['passed']=row['passed'] and row['profiles']==[
                            {'plane':'xz','corners':4,'area_mm2':(980+700)*606/2}]
                else:
                    row['passed']=not complete
            except (RuntimeError,ValueError,IndexError) as exc:
                row.update(passed=expected is None,error=str(exc),exportable_as_preview=False)
            row['model_calls_requested_but_not_run']=remote.call_count
        row['elapsed_s']=round(time.perf_counter()-start,4)
        results.append(row)
    return results

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as t:
        results=run(Path(t))
    print(json.dumps(results,ensure_ascii=False,indent=2))
