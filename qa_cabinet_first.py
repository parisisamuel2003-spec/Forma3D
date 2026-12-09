"""QA only: controlled three-view PDF fixture, independent SKP checks."""
import copy,json,re,sys
from pathlib import Path
from unittest.mock import patch
import fitz

from cabinet_projection_merge import reconcile
from engine import parse_geometry,skp
from vision import load_reference,analyze

# Frozen reference values: do not read them from the generated PDF.
EXPECTED=[
    ((0,17,0),(19,464,862)),((727,17,0),(19,464,862)),
    ((19,17,842),(708,464,20)),((19,17,0),(708,464,20)),
    ((19,473,20),(708,8,822)),((19,34,392),(708,419,16)),
    ((2,0,3),(369,17,856)),((375,0,3),(369,17,856))]
VECTOR={
    'L1':('Lateral esquerda','x',((0,19),(17,481),(0,862))),
    'L2':('Lateral direita','x',((727,746),(17,481),(0,862))),
    'T1':('Tampo','z',((19,727),(17,481),(842,862))),
    'B1':('Base','z',((19,727),(17,481),(0,20))),
    'F1':('Fundo','y',((19,727),(473,481),(20,842))),
    'P1':('Prateleira','z',((19,727),(34,453),(392,408))),
    'D1':('Porta esquerda','y',((2,371),(0,17),(3,859))),
    'D2':('Porta direita','y',((375,744),(0,17),(3,859)))}
PROJECTIONS={'frente':'xz','planta':'xy','corte':'yz'}


def make_pdf(path, missing):
    with fitz.open() as doc:
        for view,axes in PROJECTIONS.items():
            page=doc.new_page(width=820,height=620)
            page.insert_text((44,42),'ARMARIO RETO - '+view.upper(), fontsize=22)
            page.insert_text((44,66),'Projecao ortogonal. Cotas em mm a partir da mesma origem.',fontsize=11)
            for i,(key,(label,normal,values)) in enumerate(VECTOR.items()):
                a,b=(values['xyz'.index(x)] for x in axes)
                zone=(60+a[0]*.46,525-b[1]*.46,60+a[1]*.46,525-b[0]*.46)
                page.draw_rect(zone,color=(.08+i*.065,.22,.44),width=1.2,dashes=None if i<6 else '[2 2] 0')
                strings=[]
                for ax,span in zip(axes,(a,b)):
                    high=span[1]
                    if missing and ax=='z' and key=='P1':
                        high='?'
                    strings.append(f'{ax.upper()} {span[0]} : {high}')
                page.insert_text((472,120+i*34),
                    f"{key} | {label} | {normal.upper()} | {' | '.join(strings)}",fontsize=10)
            doc.save(path)


def decode_fixture(path):
    """QA adapter for visible, explicitly labelled ordinate schedules only."""
    ids,views={},{}
    pattern=re.compile(r'^(\w+) \| (.+) \| ([XYZ]) \| ([XYZ]) (\d+) : (\d+|\?) \| ([XYZ]) (\d+) : (\d+|\?)$')
    with fitz.open(path) as doc:
        for page in doc:
            lines=page.get_text().splitlines()
            heading=lines[0].split(' - ',1)[-1].lower()
            rows={}
            for line in lines[2:]:
                m=pattern.fullmatch(line)
                if not m:
                    raise ValueError('fixture row malformed')
                key,name,normal,a,a0,a1,b,b0,b1=m.groups()
                if key in ids and ids[key]!=(name,normal.lower()):
                    raise ValueError('part identity changed')
                ids[key]=(name,normal.lower())
                rows[key]={a.lower():(a0,None if a1=='?' else a1),
                           b.lower():(b0,None if b1=='?' else b1)}
            views[heading]=rows
    return ids,views


def baseline(path,index):
    im,txt,_=load_reference(path,index)
    with patch('vision._chat',side_effect=RuntimeError('QA: IA desativada')):
        try:
            result=analyze(im,txt,'')
        except RuntimeError as exc:
            return {'full_model':False,'fallback_offline_stops':True}
    return {'full_model':bool(result.get('pieces') and not result.get('questions')),
            'questions':len(result.get('questions',[])), 'parts':len(result.get('pieces',[]))}


def verify_cases(full,missing,dest):
    for file,stop in [(full,False),(missing,True)]:
        p,v=decode_fixture(file)
        r=reconcile(p,v)
        if stop:
            assert r['model'] is None and len(r['pending'])==1
            assert r['pending'][0][:2]==('P1','z') and 'espessura' in r['pending'][0][2]
            assert reconcile(p,v,{('P1','z'):0})['conflicts']
            assert reconcile(p,v,{('P1','z'):485})['conflicts']
            r=reconcile(p,v,{('P1','z'):16})
        assert r['model'],r
        spec,parts,q,_=parse_geometry(r['model'])
        assert not q and len(parts)==8
        assert [(tuple(row.xyz),tuple(row.size)) for row in parts]==EXPECTED
        assert r['model']['overall_mm']==[746,481,862]
        copyv=copy.deepcopy(v)
        copyv['planta']['T1']['x']=('19','726')
        conflict=reconcile(p,copyv)
        assert not conflict['model'] and conflict['conflicts']
        skp(spec,parts,dest/('ARMARIO_REVISAO_'+file.stem+'.skp'))
        print(file.name,'eight verified part positions', 'one thickness requested' if stop else 'no prompts')
    (dest/'native-expected.json').write_text(json.dumps(EXPECTED),encoding='ascii')


if __name__=='__main__':
    dest=Path(sys.argv[1])
    a,b=dest/'armario-completo.pdf',dest/'armario-sem-espessura.pdf'
    make_pdf(a,False); make_pdf(b,True)
    verify_cases(a,b,dest)
    print('current app baseline:',baseline(a,0))
    if len(sys.argv)>2:
        print('public-reference first page baseline:',baseline(Path(sys.argv[2]),0))
