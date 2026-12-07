"""Reproducible synthetic development and blind-style benchmark for Forma3D."""
import json,math,random,statistics,time
from pathlib import Path
import numpy as np
from cota_rank import Label,Line,features,rank,rule,score

def document_case(rng,style,drawn=True,ambiguous=False):
    ax=rng.uniform(-.18,.18)+rng.choice([0,math.pi/2])
    ux,uy=math.cos(ax),math.sin(ax)
    vx,vy=-uy,ux
    x,y=rng.uniform(300,1100),rng.uniform(300,850)
    h=rng.uniform(10,24)
    base=rng.uniform(4,25)*h
    lo,hi,side,span,parallel=style
    a=rng.uniform(-span,span)*base/2
    normal=rng.uniform(lo,hi)*h*rng.choice(side)
    label=Label(x+a*ux+normal*vx,y+a*uy+normal*vy,h,ax+rng.uniform(-.1,.1)
                if rng.random()>.23 else rng.uniform(-.08,.08))

    def line(cx,cy,theta,n,ends):
        a,b=math.cos(theta)*n/2,math.sin(theta)*n/2
        return Line(cx-a,cy-b,cx+a,cy+b,ends)
    options=[]
    if drawn:
        options.append(('truth',line(x,y,ax,base,rng.choices([0,1,2],[.05,.19,.76])[0])))
    if ambiguous:
        # Duplicate or near-duplicate dimension rails on a stacked drawing.
        # No annotated rule establishes which one is meant.
        twin=line(x,y,ax,base,2)
        options=[('noise',twin),('noise',twin)]
    else:
        for _ in range(rng.randint(4,12)):
            along=rng.uniform(-.95,.95)*base
            # Some unrelated contour segments nearly touch the text box.
            across=rng.choice([rng.uniform(-2.4,2.4),rng.uniform(-8.,8.)])*h
            err=rng.choice([rng.gauss(0,parallel),math.pi/2+rng.gauss(0,.16)])
            ends=rng.choices([0,1,2],[.68,.19,.13])[0]
            options.append(('noise',line(label.x+along*ux+across*vx,label.y+along*uy+across*vy,
                                         ax+err,rng.uniform(.21,1.55)*base,ends)))
    rng.shuffle(options)
    return label,[v for _,v in options],next((i for i,(name,_) in enumerate(options) if name=='truth'),None)

def corpus(seed,n,styles,uncertain=0):
    rng=random.Random(seed)
    return [document_case(rng,rng.choice(styles)) for _ in range(n)]+[
        document_case(rng,rng.choice(styles),drawn=False,ambiguous=(i%2==0)) for i in range(uncertain)]

TRAIN=[(.63,1.17,[-1,-1,1],.64,.2),(.42,1.4,[1],.57,.12),(.56,1.25,[-1,1],.81,.21)]
CAL=[(.54,1.34,[-1,1],.74,.28)]
HOLDOUT=[(.49,1.38,[-1,1],.72,.34),(.66,1.43,[1,-1,1],.82,.37)]
SHIFT=[(.24,1.78,[1,-1],.98,.49)]

def learn(samples):
    xx=[];yy=[];ww=[]
    for label,lines,truth in samples:
        for i,line in enumerate(lines):
            xx.append(features(label,line));yy.append(float(i==truth))
            ww.append(1 if i==truth else 1/(len(lines)-1))
    X,y,w=np.array(xx),np.array(yy),np.array(ww)
    mean=X.mean(axis=0);scale=X.std(axis=0).clip(.05)
    X=(X-mean)/scale
    co=np.zeros(X.shape[1]);b=0.
    for _ in range(350):
        p=1/(1+np.exp(-(X@co+b).clip(-50,50)))
        err=(p-y)*w
        co-=.2*((X.T@err)/w.sum()+.022*co)
        b-=.2*err.sum()/w.sum()
    return dict(mean=mean.tolist(),scale=scale.tolist(),weights=co.tolist(),bias=float(b))

def ranked(case,model):
    label,lines,truth=case
    prs=sorted(((score(features(label,line),model),i) for i,line in enumerate(lines)),reverse=True)
    return prs[0][0],prs[0][0]-prs[1][0],prs[0][1],truth

def calibrate(rows):
    # A preset development gate: at least 98% empirical precision among
    # accepted links in the independent calibration split.
    best=None
    for p in np.linspace(.55,.99,45):
        for gap in np.linspace(.06,.92,44):
            accepted=[r for r in rows if r[0]>=p and r[1]>=gap]
            if len(accepted)<100:continue
            ok=sum(r[2]==r[3] for r in accepted)
            if ok/len(accepted)>=.98 and (best is None or (ok,-len(accepted))>best[0]):
                best=((ok,-len(accepted)),[float(p),float(gap)])
    return best[1] if best else [1.,1.]

def evaluate(cases,model):
    label_n=accept=good=unres=wrong_uncertain=top=heuristic=nearest=0
    for label,lines,truth in cases:
        lab=truth is not None
        label_n+=lab;unres+=not lab
        if lab:
            top+=max(range(len(lines)),key=lambda i: score(features(label,lines[i]),model))==truth
            heuristic+=max(range(len(lines)),key=lambda i: rule(label,lines[i]))==truth
            nearest+=min(range(len(lines)),key=lambda i: sum(features(label,lines[i])[x]**2 for x in (0,3)))==truth
        pick=rank(label,lines,model)
        if pick is not None:
            accept+=1;good+=pick==truth;wrong_uncertain+=not lab
    return dict(labeled=label_n,uncertain=unres,nearest_correct=nearest,rule_correct=heuristic,
                model_top_correct=top,accepted=accept,accepted_correct=good,
                erroneous_unresolved_accepts=wrong_uncertain)

def main():
    train=corpus(6015,4200,TRAIN)
    cal=corpus(105089,900,CAL,400)
    test=corpus(701513,1400,HOLDOUT,600)
    shift=corpus(442831,850,SHIFT,360)
    model=learn(train)
    model['threshold']=calibrate([ranked(c,model) for c in cal])
    model.update(format='forma3d-experimental-cota-rank-1',enabled=False)
    Path('cota_rank_model.json').write_text(json.dumps(model,separators=(',',':'))+'\n')
    windows=[]
    for group in range(8):
        start=time.perf_counter()
        for label,lines,_ in test[:400]:rank(label,lines,model)
        windows.append((time.perf_counter()-start)*1000/400)
    out=dict(training=len(train),calibration=evaluate(cal,model),holdout=evaluate(test,model),
             wider_shift=evaluate(shift,model),median_ms_per_label=round(statistics.median(windows),4),
             model_bytes=Path('cota_rank_model.json').stat().st_size,
             threshold=model['threshold'])
    Path('benchmark.json').write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps(out,indent=2))

if __name__=='__main__':main()
