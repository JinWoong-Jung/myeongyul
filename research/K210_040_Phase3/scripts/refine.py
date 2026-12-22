"""Joint tuning of startup schedule, residuals and PD under varied dynamics."""
from search import *
KEYS=NAMES+['startup_cut']
def refine(c):
    tab=co.rows(D/f'train_{c}.csv')
    groups=[tab[i:i+3] for i in range(0,len(tab),3)]
    def base_loss(g):
        return float(g[0]['loss'])+24*abs(.4-np.mean([float(r['speed']) for r in g[:2]]))
    first=min((g for g in groups if all(int(r['complete']) and int(r['geom']) for r in g)),key=base_loss)
    origin=np.array([float(first[0][k]) for k in NAMES]+[.085])
    origin[0]+=min(.045,max(0,(.399-float(first[0]['speed']))*1.8))
    s=np.r_[S,.055]
    path=D/f'refine_{c}.csv'
    d=len(s);pop=10;mu=5
    w=np.log(mu+.5)-np.log(np.arange(1,mu+1));w/=w.sum();eff=1/(w@w)
    cc=(4+eff/d)/(d+4+2*eff/d);cs=(eff+2)/(d+eff+5)
    c1=2/((d+1.3)**2+eff)
    cm=min(1-c1,2*(eff-2+1/eff)/((d+2)**2+eff))
    damp=1+2*max(0,np.sqrt((eff-1)/(d+1))-1)+cs
    norm=np.sqrt(d)*(1-1/(4*d)+1/(21*d*d))
    C=np.eye(d);pc=np.zeros(d);ps=pc.copy();mean=pc.copy();sigma=.68
    rng=np.random.default_rng(31057)
    sigma=.41
    history=[]
    for gen in range(36):
        start=time.time()
        eig,B=np.linalg.eigh(C)
        root=(B*np.sqrt(eig))@B.T
        draws=rng.normal(size=(pop,d))@root
        draws[0]=0
        candidates=origin+np.clip(mean+sigma*draws,-3,3)*s
        candidates[:,29]=np.clip(candidates[:,29],0,.2)
        candidates[:,22]=np.clip(candidates[:,22],0,4)
        candidates[:,23:25]=np.clip(candidates[:,23:25],-.06,.4)
        seed=TRAIN[gen%5]
        k=['grip','lowV','lag8','mild','push2','mix','normal'][gen%7]
        cohort=[(gen%3,seed,l,'normal') for l in [0,1]]+[((gen+1)%3,seed,(gen//3)%2,k)]
        rows=sim(c,np.repeat(candidates,3,axis=0),cohort*pop,7)
        losses=[]
        for i in range(pop):
            pair=rows[3*i:3*i+3]
            scores=[score(r) for r in pair]
            loss=.4*np.mean(scores)+.6*max(scores)+np.mean([max(0, .4-r['speed'])*48 + max(0,r['start_peak']-1.75)*1.1+max(0,r['impact']-1.75)*3 if r['complete'] and np.isfinite(r['impact']) else 7 for r in pair])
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
        if gen%5==4:co.write(W/f'p3refine_{c}.csv',history)
    co.write(path,history)
if __name__=='__main__':
    for c in sys.argv[1:]:refine(c)


