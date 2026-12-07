"""New synthetic furniture sheets as searchable PDFs, scans and simulated phone photos."""
import argparse
from collections import Counter
import io
import json
from pathlib import Path
from time import perf_counter

import fitz
from PIL import Image, ImageEnhance, ImageFilter

from cota_confirmada import read_item
from cota_ocr_duplo import caption_lines, read_image
from vision import load_reference, offline_ocr

# Dimensions in the answer key are entered separately from the drawing captions.
CASES=(
    ('mesa-de-testes-painel','painel',
     ('03 Painel com 6 ganchos','1,38 m x 77,5 cm (LA)','MDF Cinza (Linha Exemplo) 27 mm de espessura'),
     {'largura':1380,'altura':775,'profundidade':27,'ganchos':6},()),
    ('gaveteiro-misto','gaveteiro',
     ('Gaveteiro com 8 gavetas','Dimensões externas: 498 mm x 1,42 m x 79 cm (PLA)'),
     {'largura':1420,'altura':790,'profundidade':498,'gavetas':8},()),
    ('estante-listada','estante',
     ('Estante com 3 prateleiras','Profundidade externa: 0,365 m','Largura: 82,3 cm','Altura total: 1740 mm'),
     {'largura':823,'altura':1740,'profundidade':365,'prateleiras':3},()),
    ('painel-sem-espessura','painel',
     ('Painel com 9 ganchos','955 x 1320 mm (LA)','Chapa de MDF'),
     {'largura':955,'altura':1320,'profundidade':None,'ganchos':9},('profundidade',)),
    ('cota-dobrada','gaveteiro',
     ('Gaveteiro com 7 gavetas','1710 x 657 x 482 mm (LAP)','Altura: 695 mm'),
     {'largura':1710,'altura':None,'profundidade':482,'gavetas':7},('altura',)),
    ('estante-unidade-omissa','estante',
     ('Estante','920 x 1670 x 330 (LAP)'),
     {'largura':None,'altura':None,'profundidade':None,'prateleiras':None},('largura','altura','profundidade')),
    ('altura-sem-pista','gaveteiro',
     ('Gaveteiro com 5 gavetas','Largura externa: 880 mm','Profundidade: 49,4 cm'),
     {'largura':880,'altura':None,'profundidade':494,'gavetas':5},('altura',)),
    ('dois-moveis','controle',
     ('Painel com 4 ganchos','1100 x 830 mm (LA)','Gaveteiro com 8 gavetas','870 x 920 x 410 mm (LAP)'),
     {},()),
    ('nota-acabamento','painel',
     ('Painel com 5 ganchos','Largura: 910 mm','Altura: 670 mm','Espessura da chapa: 19 mm','Escala: 1:5'),
     {'largura':910,'altura':670,'profundidade':19,'ganchos':5},()),
)


def _paper(index,lines):
    doc=fitz.open()
    p=doc.new_page(width=695,height=470)
    p.insert_text((48,45),'PRANCHA FICTICIA | CORTE DE TESTE',fontsize=15,color=(.14,.24,.34))
    for i in range(2+index%4):
        x=80+i*22
        p.draw_rect((x,95,x+240,190+i*8),color=(.37,.42,.5),width=0.9)
    p.insert_text((67+(index%2)*45,244+(index%3)*11),'\n'.join(lines),fontsize=16+(index%3),
                  color=(.06,.08,.11))
    return doc


def _photo(img,index):
    # Deterministic, no hidden answer-derived data. Light shifts, rotation and
    # JPEG export emulate capture problems, not a real camera trial.
    w,h=img.size
    skew=12+index
    img=img.transform((w,h),Image.Transform.QUAD,
                      (-skew,12,5,h-8,w+skew,h-14,w-5,-6),
                      resample=Image.Resampling.BICUBIC,fillcolor=(228,230,235))
    img=ImageEnhance.Contrast(img).enhance(.84)
    img=img.resize((round(w*.62),round(h*.62))).rotate(1.4 if index%2 else -1.3,
                resample=Image.Resampling.BICUBIC,expand=False,fillcolor=(227,230,234))
    return img.filter(ImageFilter.GaussianBlur(.5 if index%2 else .8))


def _count(grade,kind,expected,questions,gotkind,actual,asked):
    grade['folhas']+=1
    if kind=='controle':
        grade['controles_recusados']+=int(gotkind is None)
        grade['falsos_itens']+=int(gotkind is not None)
        grade['chutes']+=len(actual)
        return
    grade['tipo_certo']+=int(gotkind==kind)
    for key,value in expected.items():
        actual_value=actual.get(key)
        if value is None:
            grade['chutes']+=int(actual_value is not None)
        else:
            grade['campos']+=1
            if actual_value is None: grade['omitidos']+=1
            elif abs(actual_value-value)<=.05 and gotkind==kind: grade['certos']+=1
            else: grade['errados']+=1
    grade['chutes']+=sum(v is not None for k,v in actual.items() if k not in expected)
    grade['perguntas_certas']+=len(set(asked)&set(questions))
    grade['perguntas_extras']+=len(set(asked)-set(questions))


def run(root):
    root.mkdir(parents=True,exist_ok=False)
    totals={k:Counter() for k in ('nativo','scan_simples','scan_duplo','foto_simples','foto_duplo')}
    labels={}
    start=perf_counter()
    for i,(name,kind,rows,gold,ask) in enumerate(CASES,1):
        ident=f'{i:02}-{name}'
        native=root/(ident+'.pdf')
        imfile=root/(ident+'-foto.jpg')
        scan=root/(ident+'-scan.pdf')
        with _paper(i,rows) as d:
            d.save(native)
            px=d[0].get_pixmap(matrix=fitz.Matrix(2.1,2.1),alpha=False)
            im=Image.frombytes('RGB',(px.width,px.height),px.samples)
        im.thumbnail((1650,1650))
        jpeg=_photo(im,i)
        jpeg.save(imfile,quality=57,optimize=True)
        buf=io.BytesIO()
        im.save(buf,format='PNG')
        with fitz.open() as d:
            page=d.new_page(width=695,height=470)
            page.insert_image(page.rect,stream=buf.getvalue())
            d.save(scan)
        _,text,_=load_reference(native)
        native_result=read_item(caption_lines(text))
        _count(totals['nativo'],kind,gold,ask, native_result.kind if native_result else None,
               native_result.fields if native_result else {},[])
        labels[ident]={'tipo':kind,'dados':gold,'perguntar':ask,'leituras':{}}
        for key,path in [('scan',scan),('foto',imfile)]:
            frame,embedded,_=load_reference(path)
            assert not embedded, f'{key} não pode ter texto nativo'
            one,two=read_image(frame,offline_ocr)
            simple=one.fields if one else {}
            _count(totals[key+'_simples'],kind,gold,ask,one.kind if one else None,simple,[])
            _count(totals[key+'_duplo'],kind,gold,ask,two.kind,two.values,two.missing if two.kind else [])
            labels[ident]['leituras'][key]={'uma':simple,'duas':two.values,'estado':two.stage}
        print(ident,flush=True)
    out={'segundos':round(perf_counter()-start,2),'resumo':{k:dict(v) for k,v in totals.items()},
         'casos':labels}
    (root/'placar.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(out['resumo'],ensure_ascii=True),flush=True)
    print('Seconds:',out['segundos'],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    run(p.parse_args().root)
