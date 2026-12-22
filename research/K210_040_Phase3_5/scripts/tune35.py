from model35 import *
S=np.r_[scale*.30,.38,.055,.04,.018,.014,.014,.014,.028,.032,.024,.024,.018,.015,.06]
def score(r,natural):
    if not r['complete']:return 35-1.35*r['duration']
    if not r['geom']:return 19+min(4,abs(r['gap_mm']))
    v=r['speed'];b=max(r['impact'],r['whole_p95'])
    if not np.isfinite(b):return 22.
    return (72*abs((.4 if natural else .50)-v)+9*max(0,b-1.69)+.18*b+.012*r['max_sat']+.123*max(0,r['max_sat']-17)+
            5*r['lat_max']+7*max(r['lat_max']-.07,0)+.17*max(0,r['start_peak']-1.8)+
            .016*r['tilt_deg']+.07*max(0,r['tilt_max']-18)+.12*max(0,3-r['gap_mm'])+.004*r['work_W']+
            (1 if natural else .09)*(.11*max(0,93-r['knee_p05'])+.23*r['inward95']+.02*r['yaw_rms']+.002*r['acc']))
def optimize(tag):
    c=tag[0];nat=tag.endswith('n')
    path=D/f'train_{tag}.csv'
    d=len(S);pop=10;mu=5
    w=np.log(mu+.5)-np.log(np.arange(1,mu+1));w/=w.sum();eff=1/(w@w)
    cc=(4+eff/d)/(d+4+2*eff/d);cs=(eff+2)/(d+eff+5)
    c1=2/((d+1.3)**2+eff)
    cm=min(1-c1,2*(eff-2+1/eff)/((d+2)**2+eff))
    damp=1+2*max(0,np.sqrt((eff-1)/(d+1))-1)+cs
    norm=np.sqrt(d)*(1-1/(4*d)+1/(21*d*d))
    C=np.eye(d);pc=np.zeros(d);ps=pc.copy();mean=pc.copy();sigma=.68
    rng=np.random.default_rng(31050)
    origin=base(c)
    if not nat:origin[0]*={'A':.94,'C':.94,'B':1.053,'D':1.065}[c]
    sigma=.49
    history=[]
    for gen in range(32):
        start=time.time()
        eig,B=np.linalg.eigh(C)
        root=(B*np.sqrt(eig))@B.T
        draws=rng.normal(size=(pop,d))@root
        draws[0]=0
        candidates=origin+np.clip(mean+sigma*draws,-3,3)*S
        candidates[:,22]=np.clip(candidates[:,22],0,4)
        candidates[:,23:25]=np.clip(candidates[:,23:25],-.06,.4)
        candidates[:,29]=np.clip(candidates[:,29],0,.24)
        seed=35201+gen%7
        cohort=[(gen%3,seed,l,'lag2') for l in [0,1]]
        rows=sim(c,np.repeat(candidates,2,axis=0),cohort*pop,6.5,loc=['slow']*20)
        losses=[]
        for i in range(pop):
            pair=rows[2*i:2*i+2]
            scores=[score(r,nat) for r in pair]
            loss=.45*np.mean(scores)+.55*max(scores)
            losses.append(loss)
            for r in pair:history.append(dict(gen=gen,idx=i,loss=loss,**r,**dict(zip(LABELS,candidates[i]))))
        order=np.argsort(losses)[:mu]
        y=w@draws[order]
        mean+=sigma*y
        ps=(1-cs)*ps+np.sqrt(cs*(2-cs)*eff)*np.linalg.solve(root,y)
        h=np.linalg.norm(ps)/np.sqrt(1-(1-cs)**(2*(gen+1)))/norm<1.4+2/(d+1)
        pc=(1-cc)*pc+h*np.sqrt(cc*(2-cc)*eff)*y
        C=(1-c1-cm)*C+c1*(np.outer(pc,pc)+(1-h)*cc*(2-cc)*C)+cm*(draws[order].T*w)@draws[order]
        sigma*=np.exp(cs/damp*(np.linalg.norm(ps)/norm-1))
        best=rows[2*order[0]]
        if gen%4==3:print(tag,gen,*[round(float(j),3) for j in [min(losses),best['speed'],best['impact'],best['max_sat'],best['knee_p05'],time.time()-start]],flush=True)
    co.write(path,history)
if __name__=='__main__':
    for c in sys.argv[1:]:optimize(c)

