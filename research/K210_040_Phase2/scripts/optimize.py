"""Phase 2: frozen PPO with a symmetric residual controller and full covariance CMA-ES."""
from pathlib import Path
import sys, os, json, time, functools
ROOT=Path(__file__).resolve().parents[1]
W=ROOT.parent
sys.path.insert(0,str(W/'K210_040_Phase1/scripts'))
import experiment as x
from experiment import eng,ro,np,met,co,mod,mj
D=ROOT/'data'
T=W/'k210_phase2_temp'
for path in [D,T,ROOT/'configs']:path.mkdir(exist_ok=True)
MOTORS={'A':'stock','B':'HP_XC','C':'HP_350','D':'HP_210'}
START={'A':.536,'B':.68,'C':.70,'D':.69}
TEST=[241103,241109,241121,241133,241139]
VALID=241061
TRAIN=[241001,241007,241013,241019]
assert len(set(TEST+[VALID]+TRAIN))==10
PARAM=['command','Hz','yaw_gain','kp_scale','kd_scale','hip_width','roll_cos','roll_sin',
       'hip_bias','hip_cos','hip_sin','knee_bias','knee_cos','knee_sin','ankle_bias','ankle_cos','ankle_sin',
       'knee_cos2','ankle_sin2','hip_velocity_feedback','ankle_velocity_feedback','lateral_feedback']
scale=np.array([.063,.082,.35,.075,.10,.021,.016,.016,.043,.061,.061,.046,.06,.06,.035,.048,.048,.028,.025,.008,.008,.012])
def physical(code,z):
    bias=np.array([START[code],1.5,1.2,1,1]+[0.]*(len(PARAM)-5))
    y=bias+np.clip(z,-3,3)*scale
    y[...,0]=np.clip(y[...,0],.39,.89)
    return y
def baseline(code):
    v=physical(code,np.zeros(len(PARAM)))
    v[0]=2*x.mapping[-1]
    return v
@functools.lru_cache(6)
def engine(code,n):
    pkg=MOTORS[code]
    eng.envelope=lambda _:mod.envelope(pkg)
    models=[x.make(pkg,m,'nominal') for m in ['rep','min','max']]
    return eng.Engine('K210',models,[0]*n,threads=min(n,8))
def sim(code,pars,conditions,seconds,full=False):
    n=len(pars)
    p=np.array(pars)
    e=engine(code,n)
    sel=[m for m,s,l in conditions]
    lead=np.array([l for m,s,l in conditions])
    jitter=np.deg2rad([np.random.default_rng(s).uniform(-.65,.65,13) for m,s,l in conditions])
    e.reset(np.arange(n),sel,jitter)
    e.par[:,0:2]=p[:,3:5]
    kg=np.array([e.models[i].body_mass.sum() for i in sel])
    pred=ro.actor(x.label)
    steps=int(seconds*50)
    hist=np.zeros((steps,n,113),np.float32)
    pose=np.zeros((steps,n,10),np.float32)
    if full: traces=np.empty((steps,n,10,e.width),np.float32)
    last=np.zeros((n,13))
    phase=(np.stack([lead,lead+1],1)*np.pi+np.pi)%(2*np.pi)-np.pi
    air=np.zeros((n,2))
    initial=e.read()
    ref=initial.yaw.copy()
    smooth=np.zeros(n)
    length=np.full(n,steps)
    alive=np.ones(n,bool)
    r=initial
    for step in range(steps):
        u=min(1.,step*.02/.9)
        ramp=u*u*(3-2*u)
        diff=r.yaw-ref
        smooth=.9*smooth+.1*np.arctan2(np.sin(diff),np.cos(diff))
        cmd=np.stack([p[:,0]*ramp,np.zeros(n),np.clip(-p[:,2]*smooth,-.32,.32)],1)
        obs,_=eng.observation(e,r,cmd,last,np.where((np.linalg.norm(cmd,axis=1)>=.05)[:,None],phase,np.pi),air)
        last=pred(obs)
        cs=np.cos(phase);sn=np.sin(phase)
        action=last.copy()
        for j,k in [(2,5),(3,8),(4,11),(5,14)]:
            idx=[j,j+6]
            adj=p[:,k,None]+p[:,k+1,None]*cs+p[:,k+2,None]*sn
            if j==2:adj+=p[:,21,None]*r.gyro[:,0,None]*np.array([1,-1])
            if j==3:adj-=p[:,19,None]*r.joint_vel[:,idx]
            if j==4:adj+=p[:,17,None]*np.cos(2*phase)
            if j==5:adj+=p[:,18,None]*np.sin(2*phase)-p[:,20,None]*r.joint_vel[:,idx]
            action[:,idx]+=ramp*adj
        h=e.advance(action,full)
        if full:traces[step]=h
        r=e.read()
        hist[step]=e.f
        pose[step,:,0]=np.degrees(np.arccos(np.clip(-r.gravity[:,2],-1,1)))
        pose[step,:,1]=np.degrees(np.maximum(np.maximum(e.lim[:,0]-r.joint_pos,r.joint_pos-e.lim[:,1]),0).max(1))
        pose[step,:,2:4]=r.foot_vel[:,:,2]
        pose[step,:,4:6]=r.foot_pos[:,:,0]
        pose[step,:,6:8]=phase
        pose[step,:,8:10]=r.foot_pos[:,:,1]
        fail=ro.fallen(e,r)
        length[alive&fail]=step+1
        alive&=~fail
        if not alive.any():break
        if fail.any():e.reset(np.flatnonzero(fail),e.select[fail])
        phase=(phase+2*np.pi*.02*p[:,1,None]+np.pi)%(2*np.pi)-np.pi
        air=(air+.02)*~r.contact
    output=[]
    for i,(mass,seed,lead) in enumerate(conditions):
        ns=length[i]
        f=hist[:ns,i];k=pose[:ns,i]
        start=150 if ns>155 else 0
        com=f[:,82:85]
        gr=f[:,93:113].reshape(-1,2)/(kg[i]*9.81)
        contact=gr>=.05
        impacts=[];down=[];stride=[]
        for side in [0,1]:
            ev=[(a,b) for a,b in met.events(contact[:,side]) if a>=start*10 and a>0]
            for a,b in ev:
                impacts.append(gr[a:min(a+15,b),side].max())
                down.append(-k[max(0,a//10-2),2+side])
            stride.extend([k[(a+b)//20,8+side]-k[(c+d)//20,8+side] for (a,b),(c,d) in zip(ev,ev[1:])])
        impact=np.percentile(impacts,95) if impacts else np.nan
        speed=-(com[-1,1]-com[start,1])/max(.02,.02*(ns-start-1))
        sat=100*f[start:,13:26].mean(0)
        gap=f[:,80].min()*1000
        hit=f[:,81].max()
        rom=k[:,1].max()
        tilt=np.sqrt(np.mean(k[start:,0]**2))
        lateral=abs(com[-1,0]-com[0,0])
        row=dict(code=code,mass=['rep','min','max'][mass],seed=seed,lead=lead,duration=ns*.02,
            complete=int(alive[i]),speed=float(speed) if ns>155 else np.nan,impact=impact,landings=len(impacts),
            gap_mm=gap,hit_N=hit,rom_deg=rom,tilt_deg=tilt,lat_m=lateral,hp=max(sat[3],sat[9]),knee=max(sat[4],sat[10]),
            ap=max(sat[5],sat[11]),hr=max(sat[2],sat[8]),max_sat=max(sat),down_ms=np.mean(down) if down else np.nan,
            stride_m=np.median(stride) if stride else np.nan,com_z_mm=1000*np.ptp(com[start:,2]),
            com_x_mm=1000*np.std(com[start:,0]-np.linspace(com[start,0],com[-1,0],ns-start)),
            work_W=f[:,26:39].sum()/(ns*.02),kg=kg[i])
        if full:
            h=e.unpack(traces[:ns,i].reshape(-1,e.width))
            rom=np.degrees(np.maximum(np.maximum(e.lim[:,0]-h['q'],h['q']-e.lim[:,1]),0).max())
            row['rom_deg']=rom
            row['trace']=h
            row['pose']=k
        row['geom']=int(gap>=-.05 and hit<=.1 and rom<=2)
        row['safe']=int(alive[i] and row['geom'] and impact<=1.8 and len(impacts)>=seconds)
        row['pass040']=int(row['safe'] and .36<=speed<=.44)
        row['score']=fitness(row,seconds)
        output.append(row)
    return output
def fitness(r,sec):
    if not r['complete']:return 16+10*(1-r['duration']/sec)
    if not r['geom']:return 10+min(4,abs(r['gap_mm'])*.3+r['hit_N']*.01+r['rom_deg']*.1)
    if not np.isfinite(r['impact']) or r['landings']<sec:return 9
    v=r['speed']
    return (21*abs(.4-v)+4.3*max(0,r['impact']-1.71)+.20*r['impact']+
        .006*r['max_sat']+.002*r['hp']+.002*r['ap']+.018*r['tilt_deg']+
        1.3*r['lat_m']*6/sec+.28*max(0,3-r['gap_mm'])+.003*r['work_W']+
        .45*max(0,r['down_ms'])+.006*r['com_z_mm'])
def optimize(code,refine=False):
    stage='refine' if refine else 'search'
    path=D/f'{stage}_{code}.csv'
    if path.exists():return
    d=len(PARAM);pop=10;mu=5
    w=np.log(mu+.5)-np.log(np.arange(1,mu+1));w/=w.sum();eff=1/(w@w)
    cc=(4+eff/d)/(d+4+2*eff/d);cs=(eff+2)/(d+eff+5)
    c1=2/((d+1.3)**2+eff)
    cm=min(1-c1,2*(eff-2+1/eff)/((d+2)**2+eff))
    damp=1+2*max(0,np.sqrt((eff-1)/(d+1))-1)+cs
    norm=np.sqrt(d)*(1-1/(4*d)+1/(21*d*d))
    C=np.eye(d);pc=np.zeros(d);ps=pc.copy();mean=pc.copy();sigma=.68
    rng=np.random.default_rng(241040 if refine else 241000)
    if refine:
        first=co.rows(D/f'search_{code}.csv')
        seed=min(first,key=lambda r:float(r['loss']))
        mean=(np.array([float(seed[k]) for k in PARAM])-physical(code,mean))/scale
        sigma=.26
    history=[]
    for gen in range(20):
        start=time.time()
        eig,B=np.linalg.eigh(C)
        root=(B*np.sqrt(eig))@B.T
        draws=rng.normal(size=(pop,d))@root
        if gen==0:draws[0]=0
        trial=mean+sigma*draws
        candidates=physical(code,trial)
        cohort=[((gen%3 if refine else 0),TRAIN[gen%4],lead) for _ in range(pop) for lead in [0,1]]
        rows=sim(code,np.repeat(candidates,2,axis=0),cohort,8. if refine else 6.)
        losses=[]
        for i in range(pop):
            pair=rows[2*i:2*i+2]
            loss=.35*np.mean([r['score'] for r in pair])+.65*max(r['score'] for r in pair)
            if refine:
                loss+=max((max(0,r['impact']-1.72)*5+7*abs(.4-r['speed'])+.006*r['max_sat']) if r['complete'] and np.isfinite(r['impact']) else 10 for r in pair)
            losses.append(loss)
            for r in pair:history.append(dict(gen=gen,candidate=i,loss=loss,**r,**dict(zip(PARAM,candidates[i]))))
        order=np.argsort(losses)[:mu]
        y=w@draws[order]
        mean+=sigma*y
        ps=(1-cs)*ps+np.sqrt(cs*(2-cs)*eff)*np.linalg.solve(root,y)
        h=np.linalg.norm(ps)/np.sqrt(1-(1-cs)**(2*(gen+1)))/norm<1.4+2/(d+1)
        pc=(1-cc)*pc+h*np.sqrt(cc*(2-cc)*eff)*y
        C=(1-c1-cm)*C+c1*(np.outer(pc,pc)+(1-h)*cc*(2-cc)*C)+cm*(draws[order].T*w)@draws[order]
        sigma*=np.exp(cs/damp*(np.linalg.norm(ps)/norm-1))
        best=rows[2*order[0]]
        print(code,gen,round(min(losses),3),round(best['speed'],3),round(best['impact'],2),round(best['max_sat'],2),round(time.time()-start,1),flush=True)
        co.write(T/f'{stage}_progress_{code}.csv',history)
    co.write(path,history)
if __name__=='__main__':
    for code in sys.argv[1:]:optimize(code,os.environ.get('REFINE')=='1')

