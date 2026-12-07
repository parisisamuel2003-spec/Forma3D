"""Paired, local-only Qwen evaluation on the synthetic Forma3D caption notebook."""
import argparse
import base64
import ctypes
import hashlib
import io
import json
from pathlib import Path
import statistics
import struct
import threading
import time
import urllib.request

from caderno_cotas import AXES, CLASSES, COUNT_NAME, score

SIDES=('único','esquerda','direita')
ITEM={'type':'object','additionalProperties':False,
      'properties':{'lado':{'enum':list(SIDES)},'tipo':{'enum':list(CLASSES)},
                    **{key:{'type':['number','null']} for key in (*AXES,'quantidade')},
                    'perguntar':{'type':'array','items':{'enum':list(AXES)},'maxItems':3}},
      'required':['lado','tipo',*AXES,'quantidade','perguntar']}
SCHEMA={'type':'object','additionalProperties':False,
        'properties':{'moveis':{'type':'array','minItems':0,'maxItems':2,'items':ITEM}},
        'required':['moveis']}
PROMPT=("Leia a prancha de móveis. Use apenas cotas escritas associadas ao item certo. "
        "Converta comprimentos para milímetros, nunca use escala do desenho. "
        "Cada item vai no seu lado: único, esquerda ou direita. L=largura, A=altura, P=profundidade. "
        "Se a ordem/unidade faltar, se duas cotas do mesmo eixo brigarem ou se a cota não estiver escrita, "
        "use null e inclua o eixo em perguntar. No painel, profundidade significa espessura do MDF. "
        "Quantidade é só ganchos de painel, prateleiras de estante ou gavetas de gaveteiro declaradas, "
        "não chute pelo desenho. Use null se faltar quantidade. Responda no esquema JSON, sem explicação.")


def pretty(data):
    return json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False)


def to_example(items):
    return {'moveis':[{'lado':k,'tipo':v['kind'],
                       **{axis:v['fields'].get(axis) for axis in AXES},
                       'quantidade':v['fields'].get(COUNT_NAME[v['kind']]),
                       'perguntar':v['ask']} for k,v in items.items()]}


def decode(raw):
    items=json.loads(raw)['moveis']
    output={}
    for row in items:
        side,kind=row['lado'],row['tipo']
        if side not in SIDES or kind not in CLASSES or side in output:
            raise ValueError('item repetido ou fora do esquema')
        f={axis:row[axis] for axis in AXES}
        f[COUNT_NAME[kind]]=row['quantidade']
        if any(isinstance(v,bool) or not isinstance(v,(int,float,type(None))) for v in f.values()):
            raise ValueError('valor fora do esquema')
        output[side]={'kind':kind,'fields':f,'ask':row['perguntar']}
    return output


def source(path, image):
    import fitz
    from PIL import Image
    with fitz.open(path) as doc:
        page=doc[0]
        columns={}
        flags=fitz.TEXT_PRESERVE_LIGATURES|fitz.TEXT_PRESERVE_WHITESPACE
        for b in page.get_text('dict',flags=flags)['blocks']:
            if b['type']!=0:
                continue
            for line in b['lines']:
                x,y,_,_=line['bbox']
                if 265<y<340:
                    txt=' '.join(''.join(s['text'] for s in line['spans']).split())
                    columns.setdefault('esquerda' if x<page.rect.width/2 else 'direita',[]).append((y,txt))
        labels=[]
        for key,values in sorted(columns.items(),reverse=True):
            side='único' if len(columns)==1 else key
            labels.append(side+': '+' '.join(text for _,text in sorted(values)))
        if not image:
            return '\n'.join(labels),None
        size=600/max(page.rect.width,page.rect.height)
        px=page.get_pixmap(matrix=fitz.Matrix(size,size),alpha=False)
        im=Image.frombytes('RGB',(px.width,px.height),px.samples)
        stream=io.BytesIO()
        im.save(stream,'JPEG',quality=84)
    return '\n'.join(labels),base64.b64encode(stream.getvalue()).decode('ascii')


def examples(root):
    folder=root/'exemplos'
    items=json.loads((folder/'gabarito-exemplos.json').read_text(encoding='utf-8'))
    chunks=[]
    for name,answers in sorted(items.items()):
        labels,_=source(folder/name,False)
        chunks.append(labels+'\n'+pretty(to_example(answers)))
    return '\n---\n'.join(chunks)


def request(port,route,data=None,timeout=30):
    payload=None if data is None else pretty(data).encode()
    req=urllib.request.Request(f'http://127.0.0.1:{port}/api/{route}',data=payload,
                               headers={'Content-Type':'application/json'})
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req,timeout=timeout) as r:
        return json.load(r)


def free_memory():
    if not hasattr(ctypes,'windll'): return None
    v=ctypes.create_string_buffer(64)
    struct.pack_into('<I',v,0,64)
    return struct.unpack_from('<Q',v,16)[0]/(1024**3) if ctypes.windll.kernel32.GlobalMemoryStatusEx(v) else None


def run(args):
    tag=request(args.port,'tags',timeout=4)
    manifest=next((x for x in tag.get('models',[]) if x['name']==args.model),None)
    if not manifest:
        raise RuntimeError('Modelo local ainda não disponível.')
    demo=examples(args.root)
    assert demo and len(demo)<8000
    cases=[p for p in sorted((args.root/'avaliacao').glob('*.pdf')) if not args.only or p.stem in args.only]
    if not cases: raise ValueError('Sem PDFs de avaliação.')
    args.out.mkdir(exist_ok=False,parents=True)
    config={'model':args.model,'model_digest':manifest.get('digest'),
            'input':'imagem e legenda posicionada' if args.images else 'somente legenda posicionada',
            'examples':len(list((args.root/'exemplos').glob('*.pdf'))),
            'files':[p.name for p in cases],
            'text_sha256':hashlib.sha256(PROMPT.encode()).hexdigest(),
            'timeout':args.timeout,'num_ctx':3072,'num_predict':384,'seed':42}
    (args.out/'config.json').write_text(pretty(config),encoding='utf-8')
    predictions={'sem':{},'com':{}}
    elapsed={'sem':[],'com':[]}
    failed={'sem':0,'com':0}
    memory=[]
    stop=threading.Event()

    def sample():
        while not stop.is_set():
            left=free_memory()
            if left is not None: memory.append(left)
            stop.wait(.35)
    t=threading.Thread(target=sample,daemon=True)
    t.start()
    caps={'temperature':0,'seed':42,'num_ctx':3072,'num_predict':384,'num_thread':3,'num_gpu':0}
    try:
        with (args.out/'execucao.jsonl').open('w',encoding='utf-8') as log:
            for index,path in enumerate(cases):
                labels,img=source(path,args.images)
                for arm in (('sem','com') if index%2==0 else ('com','sem')):
                    left=free_memory()
                    if left is not None and left<.62:
                        raise RuntimeError('Pouca RAM livre para continuar com segurança.')
                    prompt=PROMPT if arm=='sem' else PROMPT+'\nExemplos corrigidos de outras pranchas:\n'+demo
                    user={'role':'user','content':'Leia somente o alvo abaixo.\n'+labels}
                    if img: user['images']=[img]
                    start=time.perf_counter()
                    row={'arm':arm,'file':path.name}
                    try:
                        result=request(args.port,'chat',{'model':args.model,'stream':False,'think':False,
                                       'keep_alive':'45s','options':caps,'format':SCHEMA,
                                       'messages':[{'role':'system','content':prompt},user]},args.timeout)
                        content=result['message']['content']
                        row.update(response=content,prompt_tokens=result.get('prompt_eval_count'),
                                   output_tokens=result.get('eval_count'),stop=result.get('done_reason'))
                        predictions[arm][path.name]=decode(content)
                    except (OSError,ValueError,KeyError,TypeError) as exc:
                        failed[arm]+=1
                        row['error']=str(exc)
                        predictions[arm][path.name]={}
                    dt=round(time.perf_counter()-start,3)
                    elapsed[arm].append(dt)
                    row['seconds']=dt
                    log.write(pretty(row)+'\n')
                    log.flush()
                    print(path.name,arm,dt,'error' if 'error' in row else 'ok',flush=True)
                if min(failed.values())>=2 and index<3:
                    raise RuntimeError('Primeiras chamadas falharam nas duas rodadas.')
    finally:
        stop.set()
        t.join()
        # The answer key is opened only after the requests, never in a prompt.
        all_gold=json.loads((args.root/'gabarito-reservado.json').read_text(encoding='utf-8'))
        gold={p.name:all_gold[p.name] for p in cases}
        summary={'config':config,'min_ram_available_gib':round(min(memory),2) if memory else None}
        for arm,values in predictions.items():
            (args.out/f'{arm}.json').write_text(pretty(values),encoding='utf-8')
            summary[arm]={'requests':len(values),'failed':failed[arm],'score':score(gold,values)['total'],
                          'median_seconds':statistics.median(elapsed[arm]) if elapsed[arm] else None}
        (args.out/'resumo.json').write_text(pretty(summary)+'\n',encoding='utf-8')
        print(pretty(summary),flush=True)
        try:
            request(args.port,'generate',{'model':args.model,'keep_alive':0},timeout=4)
        except Exception:
            pass


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--port',type=int,default=17798)
    p.add_argument('--model',default='qwen3.5:0.8b')
    p.add_argument('--only',nargs='+')
    p.add_argument('--images',action='store_true')
    p.add_argument('--timeout',type=int,default=45)
    run(p.parse_args())


if __name__=='__main__':
    main()
