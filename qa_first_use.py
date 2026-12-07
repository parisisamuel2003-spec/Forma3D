"""Clean install fast-path probe: it uses OCR assets from the real install."""
import json, sys, tempfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw, ImageFont
import ezdxf
from openskp import SkpFile
from engine import parse_geometry,skp,dxf
from vision import analyze,offline_ocr
from export_files import write_new_file

installed=Path(sys.argv[1])
report=Path(sys.argv[2])
im=Image.new('RGB',(1420,1050),'white')
draw=ImageDraw.Draw(im)
font=ImageFont.truetype('arial.ttf',40)
for i,line in enumerate([
    'Armario retangular - 2 portas',
    'Largura: 1137 mm',
    'Altura: 804 mm',
    'Profundidade: 379 mm',
    'Fundo: 6 mm',
]):
    draw.text((170,600+i*66),line,font=font,fill='black')
draw.rectangle((245,95,1100,505),outline='black',width=4)
draw.line((673,95,673,505),fill='black',width=4)
ocr=offline_ocr(im,installed/'tessdata',language='por+eng')
if not all(str(x) in ocr for x in (1137,804,379)):
    raise ValueError('OCR dos dados instalados divergente')
with patch('vision._chat',side_effect=AssertionError('O modo leve não deve usar IA generativa')), patch('vision.offline_ocr',return_value=ocr), patch('vision.read_orthographic_cabinet',return_value=None), patch('vision.read_dimensioned_cabinet',return_value=None):
    data=analyze(im,'','')
s,parts,questions,warnings=parse_geometry(data)
assert not questions and data['overall_mm']==[1137,379,804],data
assert len(parts)==7 and any(p.name=='Fundo' and 6 in p.size for p in parts)
with tempfile.TemporaryDirectory() as out:
    root=Path(out)
    write_new_file(root/'Forma3D_PREVIA.skp',lambda path:skp(s,parts,path))
    write_new_file(root/'Forma3D_PREVIA_faces.dxf',lambda path:dxf(s,parts,path,faces=True))
    model=SkpFile.open(root/'Forma3D_PREVIA.skp').parse()
    doc=ezdxf.readfile(root/'Forma3D_PREVIA_faces.dxf')
    assert len(model.root.instances)==7
    faces=len(doc.modelspace().query('3DFACE'))
    assert faces==42 and doc.units==4 and not doc.audit().errors
report.write_text(json.dumps({'clean_install_assets':True,'real_local_ocr':True,'generative_model_needed':False,'validation':'software parsers','bbox_mm':[1137,379,804],'skp_components':7,'dxf_faces':faces},indent=2),encoding='utf-8')
print(report.read_text(),flush=True)
