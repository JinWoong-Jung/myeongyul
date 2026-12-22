"""Follow-up on the W350 reserve bottleneck. Separate development and blind sets."""
from choose import *
motor=sys.argv[1] if __name__=='__main__' and len(sys.argv)>1 else 'C'
prefix='margin' if motor=='C' else 'margin_'+motor
def merit(r):
    if not r['complete'] or not r['geom'] or not np.isfinite(r['impact']):return 35-r['duration']
    return (100*abs(.4-r['speed'])+12*max(0,max(r['whole_p95'],r['impact'])-1.69)
       +.075*r['max_sat']+.045*(r['hp']+r['ap'])+.16*max(0,r['max_sat']-18)
       +6*r['lat_max']+.1*max(0,r['tilt_max']-16)+.10*max(0,3-r['gap_mm']))
def tune():
    c=motor
    while not (F/f'{c}.json').exists():time.sleep(2)
    origin=params(c,'speed')
    s=np.r_[S,.055]
    path=D/f'{prefix}_train.csv'
    d=len(s);pop=10;mu=5
    w=np.log(mu+.5)-np.log(np.arange(1,mu+1));w/=w.sum();eff=1/(w@w)
    cc=(4+eff/d)/(d+4+2*eff/d);cs=(eff+2)/(d+eff+5)
    c1=2/((d+1.3)**2+eff)
    cm=min(1-c1,2*(eff-2+1/eff)/((d+2)**2+eff))
    damp=1+2*max(0,np.sqrt((eff-1)/(d+1))-1)+cs
    norm=np.sqrt(d)*(1-1/(4*d)+1/(21*d*d))
    C=np.eye(d);pc=np.zeros(d);ps=pc.copy();mean=pc.copy();sigma=.68
    rng=np.random.default_rng(31300)
    sigma=.36
    history=[]
    for gen in range(40):
        start=time.time()
        eig,B=np.linalg.eigh(C)
        root=(B*np.sqrt(eig))@B.T
        draws=rng.normal(size=(pop,d))@root
        draws[0]=0
        candidates=origin+np.clip(mean+sigma*draws,-3,3)*s
        candidates[:,29]=np.clip(candidates[:,29],0,.2)
        candidates[:,22]=np.clip(candidates[:,22],0,4)
        candidates[:,23:25]=np.clip(candidates[:,23:25],-.06,.4)
        seed=[31301,31303,31307,31309][gen%4]
        k=['lag4','normal','grip','normal','lowV','normal','push2'][gen%7]
        cohort=[(gen%3,seed,l,'normal') for l in [0,1]]+[((gen+1)%3,seed,(gen//3)%2,k)]
        rows=sim(c,np.repeat(candidates,3,axis=0),cohort*pop,7)
        losses=[]
        for i in range(pop):
            pair=rows[3*i:3*i+3]
            scores=[merit(r) for r in pair]
            loss=.7*np.mean(scores)+.30*max(scores)
            losses.append(loss)
            for r in pair:history.append(dict(gen=gen,idx=i,loss=loss,**r,**dict(zip(KEYS,candidates[i]))))
        order=np.argsort(losses)[:mu]
        y=w@draws[order]
        mean+=sigma*y
        ps=(1-cs)*ps+np.sqrt(cs*(2-cs)*eff)*np.linalg.solve(root,y)
        h=np.linalg.norm(ps)/np.sqrt(1-(1-cs)**(2*(gen+1)))/norm<1.4+2/(d+1)
        pc=(1-cc)*pc+h*np.sqrt(cc*(2-cc)*eff)*y
        C=(1-c1-cm)*C+c1*(np.outer(pc,pc)+(1-h)*cc*(2-cc)*C)+cm*(draws[order].T*w)@draws[order]
        sigma*=np.exp(cs/damp*(np.linalg.norm(ps)/norm-1))
        best=rows[3*order[0]]
        print(c,gen,k,*[round(float(j),3) for j in [min(losses),best['speed'],best['impact'],best['max_sat'],time.time()-start]],flush=True)
        if gen%5==4:co.write(W/f'p3reserve_{c}.csv',history)
    co.write(path,history)

def confirm():
    groups=co.rows(D/f'{prefix}_train.csv')[::3]
    winners=sorted(groups,key=lambda a:float(a['loss']))[:12]
    dev=[(m,31327,l,'normal') for m in range(3) for l in range(2)]+[(i%3,31333,i%2,k) for i,k in enumerate(['grip','lowV','lag8','mild','push2','mix'])]
    allrows=[];options=[]
    for st in range(0,len(winners),3):
        keys=winners[st:st+3]
        pp=[[float(r[k]) for k in KEYS] for r in keys]
        rows=sim(motor,np.repeat(pp,len(dev),axis=0),dev*len(keys),10)
        for i,k in enumerate(keys):
            rr=rows[i*len(dev):(i+1)*len(dev)]
            tag=k['gen']+'_'+k['idx']
            allrows+=[dict(name=tag,**r) for r in rr]
            n=rr[:6]
            val=(sum(r['route'] for r in n),sum(r['goal'] for r in n),sum(r['route'] and .39<=r['speed']<=.41 for r in n),sum(r['route'] for r in rr),-np.mean([merit(r) for r in rr]))
            options.append((val,tag,pp[i]))
    best=max(options)
    print('margin',best[:2])
    co.write(D/f'{prefix}_dev.csv',allrows)
    co.savejson(F/f'{prefix}.json',dict(id=best[1],parameters=dict(zip(KEYS,best[2]))))
if __name__=='__main__':
    tune();confirm()

