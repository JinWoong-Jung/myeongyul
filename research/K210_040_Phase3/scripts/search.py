from plant import *
TRAIN=[31011,31013,31027,31033,31039]
S=np.r_[scale*.34,.75,.105,.08,.026,.021,.022,.022]
def score(r):
    if not r['complete']:return 27-1.35*r['duration']
    if not r['geom']:return 13+min(4,abs(r['gap_mm']))
    v=r['speed'];b=max(r['impact'],r['whole_p95'])
    if not np.isfinite(b):return 17.
    return (40*abs(.4-v)+8*max(0,b-1.69)+.2*b+.025*r['max_sat']+.006*r['ap']+.004*r['hp']+
            4*r['lat_max']+2*max(r['lat_max']-.07,0)+.12*max(0,r['start_peak']-1.8)+
            .012*r['tilt_deg']+.05*max(0,r['tilt_max']-18)+.10*max(0,3-r['gap_mm'])+.005*r['work_W'])
def optimize(c):
    path=D/f'train_{c}.csv'
    d=len(S);pop=10;mu=5
    w=np.log(mu+.5)-np.log(np.arange(1,mu+1));w/=w.sum();eff=1/(w@w)
    cc=(4+eff/d)/(d+4+2*eff/d);cs=(eff+2)/(d+eff+5)
    c1=2/((d+1.3)**2+eff)
    cm=min(1-c1,2*(eff-2+1/eff)/((d+2)**2+eff))
    damp=1+2*max(0,np.sqrt((eff-1)/(d+1))-1)+cs
    norm=np.sqrt(d)*(1-1/(4*d)+1/(21*d*d))
    C=np.eye(d);pc=np.zeros(d);ps=pc.copy();mean=pc.copy();sigma=.68
    rng=np.random.default_rng(31050)
    origin=old(c)
    origin[22]=1.75
    origin[0]*={'A':1.04,'C':1.045,'B':1.035,'D':1.02}[c]
    sigma=.68
    history=[]
    for gen in range(26):
        start=time.time()
        eig,B=np.linalg.eigh(C)
        root=(B*np.sqrt(eig))@B.T
        draws=rng.normal(size=(pop,d))@root
        draws[0]=0
        candidates=origin+np.clip(mean+sigma*draws,-3,3)*S
        candidates[:,22]=np.clip(candidates[:,22],0,4)
        candidates[:,23:25]=np.clip(candidates[:,23:25],-.06,.4)
        seed=TRAIN[gen%5]
        k=['grip','lowV','mild','lag8','mix','push2'][gen%6]
        cohort=[(gen%3,seed,l,'normal') for l in [0,1]]+[((gen+1)%3,seed,gen%2,k)]
        rows=sim(c,np.repeat(candidates,3,axis=0),cohort*pop,6)
        losses=[]
        for i in range(pop):
            pair=rows[3*i:3*i+3]
            scores=[score(r) for r in pair]
            loss=.45*np.mean(scores)+.55*max(scores)
            losses.append(loss)
            for r in pair:history.append(dict(gen=gen,idx=i,loss=loss,**r,**dict(zip(NAMES,candidates[i]))))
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
        if gen%5==4:co.write(W/f'p3progress_{c}.csv',history)
    co.write(path,history)
if __name__=='__main__':
    for c in sys.argv[1:]:optimize(c)
