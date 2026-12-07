"""Paired holdout: vector PDF, screenshot, raster PDF and simulated camera.
Cases are fictional and not training data. Real OCR, no VLM.
"""
import argparse
import json
import time
from pathlib import Path
from unittest.mock import patch

import fitz
from PIL import Image, ImageEnhance, ImageFilter
from openskp import SkpFile
from engine import parse_geometry, skp
from profile_geometry import signed_area
import vision
from vision import analyze, load_reference

CASES = {
    "chapa": (["Painel - uma chapa retangular", "Largura: 1132 mm", "Profundidade: 467 mm",
        "Espessura: 23 mm"], [[1132,467,23]], None),
    "tampo_l": (["Tampo unico em L", "Largura: 1487 mm", "Profundidade: 849 mm",
        "Altura: 27 mm", "Espessura da chapa: 27 mm", "Retorno a direita",
        "Faixa traseira: 347 mm de profundidade", "Largura do braco direito: 417 mm"],
        [[1487,849,27]], 1487*849-(1487-417)*(849-347)),
    "tampo_u_uma_cota": (["Tampo unico em U", "Largura: 1772 mm", "Profundidade: 968 mm",
        "Altura: 31 mm", "Espessura da chapa: 31 mm", "Faixa traseira: 357 mm de profundidade",
        "Abertura na frente", "Largura do braco esquerdo: 429 mm"], [[1772,968,31]], 1772*968-(1772-429-481)*(968-357)),
    "estante": (["Estante aberta de uma coluna sem fundo", "Largura: 978 mm", "Altura: 1681 mm",
        "Profundidade: 372 mm", "Espessura das chapas: 18 mm", "Prateleiras na profundidade total",
        "Chapas horizontais entre as laterais", "Altura da face inferior da prateleira 1: 321 mm",
        "Altura da face inferior da prateleira 2: 716 mm", "Altura da face inferior da prateleira 3: 1142 mm"],
        [[18,372,1681]]*2+[[942,372,18]]*5, None),
    "chapa_conflito": (["Painel - uma chapa retangular", "Largura: 1132 mm", "Profundidade: 467 mm",
        "Espessura: 23 mm", "Largura: 1282 mm"], None, None),
    "semicircular_com_furo": (["Tampo semicircular", "Diametro: 1198 mm", "Profundidade: 599 mm",
        "Espessura: 22 mm", "Furo passante central de 96 mm"], None, None),
}
POINTS = {
    "tampo_l": [(0,0),(1070,0),(1070,502),(1487,502),(1487,849),(0,849)],
    "tampo_u_uma_cota": [(0,0),(429,0),(429,611),(1291,611),(1291,0),(1772,0),(1772,968),(0,968)],
}

def draw(path, case, lines):
    with fitz.open() as doc:
        p=doc.new_page(width=780,height=490)
        p.insert_text((44,38),"PRANCHA DE ESTUDO   /   DIMENSOES EM MM",fontsize=12,color=(.19,.23,.32))
        p.draw_line((43,50),(738,50),color=(.2,.3,.45))
        p.insert_text((45,89),"VISTA DE REFERENCIA",fontsize=10)
        if case in POINTS:
            pts=POINTS[case]; p.draw_polyline([(53+x*.18,113+y*.18) for x,y in pts+pts[:1]],width=1.7)
        elif case=="estante":
            for y in (111,160,220,285,350):
                p.draw_line((70,y),(228,y),width=1.5)
            for x in (70,77,221,228):
                p.draw_line((x,111),(x,350),width=1.5)
        elif case=="semicircular_com_furo":
            import math
            curve=[(192+120*math.cos(i*math.pi/40),120+120*math.sin(i*math.pi/40)) for i in range(41)]
            p.draw_polyline(curve+curve[:1],width=1.75)
            p.draw_circle((192,168),9.6,width=1.35)
        else:
            p.draw_rect((65,121,295,233),width=1.7)
        for i,line in enumerate(lines):
            p.insert_text((390,109+i*25),line,fontsize=12,fontname='hebo' if i==0 else 'helv')
        p.insert_text((46,443),"Controle de pranchas | Sem escala. Valores escritos prevalecem.",fontsize=10)
        doc.save(path)

def variants(path):
    with fitz.open(path) as doc:
        px=doc[0].get_pixmap(matrix=fitz.Matrix(1.8,1.8),alpha=False)
    im=Image.frombytes("RGB",(px.width,px.height),px.samples)
    png=path.with_suffix(".png"); im.save(png)
    scan=path.with_name(path.stem+"_scan.pdf")
    with fitz.open() as doc:
        p=doc.new_page(width=780,height=490)
        p.insert_image(p.rect,filename=png)
        doc.save(scan)
    photo=path.with_suffix(".jpg")
    w,h=im.size
    cam=im.transform((w,h),Image.Transform.AFFINE,(1,.028,-10,-.035,1,37),
        resample=Image.Resampling.BICUBIC,fillcolor=(223,222,215))
    ImageEnhance.Contrast(cam.filter(ImageFilter.GaussianBlur(.45))).enhance(.80).save(photo,quality=53)
    return {"pdf":path,"png":png,"scan":scan,"foto_simulada":photo}

def run(root):
    outcomes=[]
    for name,(labels,sizes,area) in CASES.items():
        pdf=root/(name+".pdf")
        if not pdf.exists(): draw(pdf,name,labels)
        for fmt,path in variants(pdf).items():
            row={"caso":name,"formato":fmt}
            start=time.perf_counter()
            session={}
            with patch("vision._chat",side_effect=RuntimeError("VLM desligado nesta rodada")) as model, \
                 patch("vision.offline_ocr",wraps=vision.offline_ocr) as ocr:
                try:
                    im,txt,_=load_reference(path)
                    result=analyze(im,txt,"",session=session)
                    q=result.get("questions",[])
                    row["perguntas"]=q[:]
                    if name=="tampo_u_uma_cota" and len(q)==1 and "direito" in q[0]:
                        result=analyze(im.copy(),txt,q[0]+": 481 mm",session=session)
                    spec,parts,remaining,_=parse_geometry(result)
                    kind=(result.get("visual_draft") or {}).get("kind")
                    row["restantes"]=remaining
                    row["tipo"]=kind
                    is_skp=bool(parts and not remaining and kind not in ("envelope","estimated","diagram"))
                    row["exportou"]=is_skp
                    if is_skp:
                        out=root/f"{name}_{fmt}.skp"
                        skp(spec,parts,out)
                        content=SkpFile.open(out).parse()
                        row["pecas"]=len(content.root.instances)
                        row["medidas"]=[list(p.size) for p in parts]
                        if area is not None:
                            row["area"]=[signed_area(p.profile.points_mm) for p in parts if p.profile]
                        if name=="estante":
                            row["alturas"]=[p.xyz[2] for p in parts if p.name.startswith("Prateleira")]
                        ask_ok=(len(q)==1 and "direito" in q[0]) if name=="tampo_u_uma_cota" else not q
                        right=bool(sizes and len(sizes)==row["pecas"] and sorted(sizes)==sorted(row["medidas"])
                            and (area is None or row.get("area")==[area])
                            and (name!="estante" or row.get("alturas")==[321,716,1142]))
                        row["resultado"]="correto" if ask_ok and right else "exportacao_incorreta"
                    else:
                        row["resultado"]="bloqueado_sem_modelo" if sizes is None else "nao_exportou"
                except (RuntimeError,ValueError,IndexError,OSError) as exc:
                    row.update(exportou=False,erro=str(exc),
                        resultado="bloqueado_sem_modelo" if sizes is None else "nao_exportou")
                row["chamadas_ocr"]=ocr.call_count
                row["tentativas_vlm"]=model.call_count
            row["segundos"]=round(time.perf_counter()-start,3)
            outcomes.append(row)
            print(json.dumps(row,ensure_ascii=True),flush=True)
    return outcomes

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    rows=run(args.output)
    (args.output/"resultado.json").write_text(json.dumps(rows,indent=2,ensure_ascii=False),encoding="utf-8")

