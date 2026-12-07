"""Diagnostic only: rotated OCR on synthetic sheets; never creates geometry."""
import re
import tempfile
from pathlib import Path
from io import BytesIO

from PIL import Image, ImageFilter
from test_elevation_pdf import render
from vision import offline_ocr
from ocr_vertical_localizado import candidates

PILOT=Path(__file__).parent/'test_fixtures/piloto_foto_cotada/pranchas.html'
NUMBER=re.compile(r'(?<![\w.,])\d+(?:[.,]\d+)?(?![\w.,])')
COORD=re.compile(r'^\s*\d+\s*,\s*\d+\s*:')

def words(img):
    lines=[]
    for line in offline_ocr(img,language='por+eng').splitlines():
        if COORD.match(line):
            break
        lines.append(line)
    return set(NUMBER.findall(' '.join(lines)))

def run():
    scores={n:[0,0] for n in ('original','pagina_girada','recorte_girado','candidato_localizado')}
    # Values below are for scoring only, never passed to recognition.
    expected={'P01':'603','P02':'481','P03':'537'}
    with tempfile.TemporaryDirectory(prefix='forma3d-giro-') as tmp:
        html=PILOT.read_text(encoding='utf-8')
        for key,svg in re.findall(r'<section id="(P\d+)">.*?(<svg.*?</svg>)',html,re.S):
            _,path=render(key,svg,Path(tmp))
            with Image.open(path) as image:
                original=image.convert('RGB')
            small=original.resize((original.width*2//3,original.height*2//3)).filter(ImageFilter.GaussianBlur(.65))
            buf=BytesIO();small.save(buf,format='JPEG',quality=55);buf.seek(0)
            with Image.open(buf) as read:
                jpeg=read.convert('RGB')
            for name,img in [('png',original),('jpeg_simulado',jpeg)]:
                # Fixed zone of the printed pilot layout, not automatic ROI detection.
                target=img.crop((round(img.width*110/940),round(img.height*207/560),
                                 round(img.width*154/940),round(img.height*287/560)))
                found={'original':words(img),
                       'pagina_girada':words(img.transpose(Image.Transpose.ROTATE_270)),
                       'recorte_girado':words(target.transpose(Image.Transpose.ROTATE_270)),
                       'candidato_localizado':{n.text for n in candidates(img,offline_ocr)}}
                for k,read in found.items():
                    scores[k][0]+=expected[key] in read
                    scores[k][1]+=1
                print(key,name,sorted(found['original']),sorted(found['pagina_girada']),sorted(found['recorte_girado']),sorted(found['candidato_localizado']),flush=True)
    print(scores,flush=True)

if __name__=='__main__':
    run()
