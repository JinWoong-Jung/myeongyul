"""Matched-seed fine-tuning. Counts vector environments, not optimizer updates or physics ticks."""
import argparse,csv,dataclasses,hashlib,json,time
from engine import *
from model62 import writecsv
from sim.walk import gait
N=100
T=25
HORIZON=1000
PARAMS=("kp","kd","motor_torque","motor_speed","brake","backlash_rad","actuation_delay_substeps","legacy","voltage_ratio","push_x_N","push_y_N","reserved")
def masses(pack):
    cases=[("rep","nominal","stock"),("min","nominal","stock"),("max","nominal","stock"),("rep","nominal","sole_soft"),("max","nominal","sole_firm"),("min","nominal","sole_soft")]
    models=[]
    for i,(mass,cond,pose) in enumerate(cases):
        m=model(dict(pack=pack,mass=mass,condition=cond,pose=pose))
        if i>=3:
            for g in ("floor","l_sole","r_sole"):m.geom_friction[m.geom(g).id,0]=[.68,.55,.78][i-3]
            m.dof_frictionloss[addresses(m)[1]]*=([.8,1.2,1.15][i-3])
            mj.mj_setConst(m,mj.MjData(m))
        models.append(m)
    return models

class Experiment:
    def __init__(self,pack,n=N,threads=8,method="C"):
        self.pack=pack;self.method=method;self.n=n;self.rng=np.random.default_rng(SEED);self.done=0
        self.e=Engine(pack,masses(pack),np.zeros(n,int),threads);self.k=rewards.setup(tuple(names),self.e.home,self.e.lim[:,0],self.e.lim[:,1])
        self.bw=np.array([m.body_mass.sum()*9.81 for m in self.e.models]);self.counter=np.zeros(n,int)
        self.phase=np.zeros((n,2));self.last=np.zeros((n,13));self.air=np.zeros((n,2));self.peak=self.air.copy()
        self.contact=np.zeros((n,2),bool);self.prev_obs=np.zeros((n,52));self.lag=np.zeros(n,bool)
        self.target=np.zeros(n);self.turn=np.zeros(n);self.cmd=np.zeros((n,3));self.target_now=np.zeros(n)
        self.switch=np.zeros(n,int);self.freq=np.zeros(n);self.push=np.zeros(n);self.push_at=np.zeros(n,int)
        self.smoothed=np.zeros(n);self.old_y=np.zeros(n);self.since=np.zeros((n,2))
        self.reset(np.arange(n))
    @property
    def stage(self):return 0 if self.done<250000 else 1 if self.done<500000 else 2
    def reset(self,rows):
        if not len(rows):return
        n=len(rows);rng=self.rng;e=self.e;stage=self.stage;s=[0,.5,1][stage]
        mi=rng.choice([0] if stage==0 else [0,0,0,1,2] if stage==1 else [0,0,1,2,3,4,5],size=n)
        e.reset(rows,mi,rng.uniform(-1,1,(n,13))*np.radians(1.)*s if stage else None)
        e.par[rows]=np.array([1.,1,1,1,1,0,0,0,1,0,0,0])
        if stage:
            e.par[rows,:5]=1+s*rng.uniform([-.1,-.08,-.12,-.08,-.20],[.1,.08,0,0,0],(n,5))
            e.par[rows,5]=np.radians(rng.uniform(0,1.3*s,n));e.par[rows,6]=rng.integers(0,1+stage,n)
            e.par[rows,8]=rng.uniform(1-.0475*s,1,n)
        self.counter[rows]=0;self.phase[rows]=(np.stack([np.zeros(n),np.full(n,np.pi)],1)+rng.integers(0,2,n)[:,None]*np.pi+np.pi)%(2*np.pi)-np.pi
        self.last[rows]=0.;self.air[rows]=0.;self.peak[rows]=0.;self.contact[rows]=False;self.prev_obs[rows]=0.;self.lag[rows]=rng.random(n)<(.15*s)
        self.since[rows]=1000;self.smoothed[rows]=0;self.old_y[rows]=e.f[rows,83]
        self.target[rows]=rng.choice([0,.05,.10,.15,.2,.2,.2],n)
        self.turn[rows]=np.where((rng.random(n)<.12*s),rng.choice([-.32,.32],n),0)
        self.switch[rows]=np.where(rng.random(n)<(.20+.15*s),rng.integers(170,420,n),2000)
        self.freq[rows]=1.5+rng.uniform(-.06,.06,n)*s
        self.push_at[rows]=rng.integers(140,500,n);self.push[rows]=rng.uniform(-3.5,3.5,n)*s
    def obs(self):
        u=np.clip(self.counter/45,0,1);up=u*u*(3-2*u)
        down=1-np.clip((self.counter-self.switch)/30,0,1)
        self.target_now=self.target*up*down
        self.cmd[:,0]=self.target_now*SCALE[self.pack];self.cmd[:,2]=self.turn*up*down
        ph=np.where((np.linalg.norm(self.cmd,axis=1)>=.05)[:,None],self.phase,np.pi)
        self.ph=ph
        a,c=observation(self.e,self.e.read(),self.cmd,self.last,ph,self.air,None)
        if self.stage:
            noise=self.rng.uniform(-1,1,a.shape);noise[:,6:9]=0;noise[:,35:]=0
            a+=noise*np.r_[[.035]*3,[.009]*3,[0]*3,[.005]*13,[.16]*13,[0]*17]*self.stage/2
        use=self.lag&(self.counter>0);old=self.prev_obs.copy();self.prev_obs=a.copy();a[use]=old[use];c[:,:52]=a
        return a,c
    def step(self,action):
        e=self.e;pushing=(self.counter>=self.push_at)&(self.counter<self.push_at+4);e.par[:,9]=self.push*pushing
        e.advance(action)
        r=e.read();first=(self.air>0)&(r.contact|self.contact);self.air+=.02;self.peak=np.maximum(self.peak,r.foot_pos[...,2]);f=e.f
        load=r.foot_force/np.maximum(r.foot_force.sum(1,keepdims=True),1.e-9)
        util=np.minimum(1,np.abs(f[:,52:65])/np.maximum(.05,e.hold))
        sig=rewards.Signals(self.cmd,r.linvel,r.gyro,r.gravity,r.joint_pos,r.joint_vel,e.mem[:,13:26],f[:,52:65],util,
                            action,self.last,r.foot_pos,r.foot_vel,r.foot_up,r.corner_z,r.contact,first,self.air,self.peak,self.ph,load,r.feet_lateral,r.sole_gap<.01)
        base=rewards.terms(sig,self.k);classic=rewards.total(base,.02)
        actual=(self.old_y-f[:,83])/.02;self.smoothed=.92*self.smoothed+.08*actual
        self.old_y=f[:,83].copy();self.since+=.02;self.since[r.contact&~self.contact]=0.
        contacts=r.foot_force>.05*self.bw[e.select,None];sat=f[:,13:26]
        err=self.smoothed-self.target_now;bad=fallen(e,r)
        terms={"team":.22*classic,"speed":.02*3.5*np.exp(-(err/.065)**2),
               "progress":.02*.8*np.clip(self.smoothed/.2,-1,1)*(self.target_now>.025),
               "upright":.02*.6*(-r.gravity[:,2]),"balance":-.02*(2*(r.gravity[:,:2]**2).sum(1)+1.5*np.maximum(0,home[2]-.025-r.base_height)),
               "landing":-.02*.28*np.maximum(0,f[:,78:80].max(1)/self.bw[e.select]-1.8),
               "knee_extension":-.02*.075*(np.clip(-r.joint_vel[:,[4,10]],0,12)*(self.since<.12)*contacts).sum(1),
               "saturation":-.02*.42*sat[:,[2,3,4,5,6,8,9,10,11,12]].mean(1),
               "cad":-.02*.45*np.clip((.010-f[:,80])/.010,0,2),
               "flight":-.02*.20*~contacts.any(1),"energy":-.014*f[:,26:39].sum(1),
               "fall":-.85*bad}
        reward=classic if self.method=="B" else sum(terms.values())
        self.contact=r.contact.copy();self.air*=~r.contact;self.peak*=~r.contact
        self.last=action.copy();self.phase=(self.phase+2*np.pi*.02*self.freq[:,None]+np.pi)%(2*np.pi)-np.pi;self.counter+=1
        trunc=(self.counter>=HORIZON)&~bad;done=bad|trunc
        stats={**{k:float(v.mean()) for k,v in terms.items()},"old_reward":float(classic.mean()),"reward":float(reward.mean()),
               "forward_m_s":float(actual.mean()),"speed_error_abs":float(np.abs(err).mean()),"falls":int(bad.sum()),
               "episodes":int(done.sum()),"finished_length_sum":int(self.counter[done].sum()),
               "cad_min_mm":float(f[:,80].min()*1000),"sat_share":float(sat.mean())}
        if self.method=="B":stats.update({"original_"+k:float(np.mean(v)*rewards.ALL_WEIGHTS[k]*.02) for k,v in base.items()})
        self.reset(np.flatnonzero(done))
        return np.nan_to_num(reward).clip(-10,10),bad,trunc,stats
    def snapshot(self):
        e=self.e
        return {"arrays":{k:v for k,v in vars(self).items() if isinstance(v,np.ndarray)},
                "engine":{k:getattr(e,k) for k in ("select","states","sensor","f","mem","par")},"rng":self.rng.bit_generator.state}
    def restore(self,s):
        e=self.e;v=s["engine"];e.reset(np.arange(self.n),v["select"])
        for i,d in enumerate(e.datas):
            m=e.models[v["select"][i]];z=v["states"][i];d.time=z[0];d.qpos[:]=z[1:1+m.nq];d.qvel[:]=z[1+m.nq:]
            mj.mj_forward(m,d);d.sensordata[:]=v["sensor"][i]
        for k,x in v.items():getattr(e,k)[:]=x
        for k,x in s["arrays"].items():setattr(self,k,x.copy())
        self.rng.bit_generator.state=s["rng"]

def start_learner():
    b=train.load(ORIGINAL,seed_offset=SEED);l=b.learner
    l.config=dataclasses.replace(l.config,unroll=T,learning_rate=2.5e-5,epochs=2,minibatches=4,entropy_cost=.001,desired_kl=.006)
    for g in l.optimizer.param_groups:g["lr"]=2.5e-5
    l._generator.manual_seed(SEED)
    return l

def run(pack,method,budget,n=N,threads=8,benchmark=False):
    exp=Experiment(pack,n,threads,method);l=start_learner()
    log=ROOT/"training_logs"/f"{pack}_{method}.csv";save=TMP/f"{pack}_{method}_resume.pt"
    obs=exp.obs();elapsed=0.;update=0
    if not benchmark and save.exists():
        s=torch.load(save,weights_only=False,map_location="cpu");l.load_state(s);l._generator.set_state(s["generator"]);exp.done=s["new_transitions"];exp.restore(s["environment"]);obs=s["obs"];elapsed=s["elapsed_s"];update=s["updates"]
        if log.exists():
            import pandas as pd
            z=pd.read_csv(log);z[z.transitions<=exp.done].to_csv(log,index=False)
    while exp.done<budget:
        tic=time.perf_counter();rows=[[] for _ in range(7)];stats=[]
        for _ in range(T):
            actor,critic=obs;action,raw,lp=l.act(actor);reward,term,trunc,stat=exp.step(action);stats.append(stat)
            for buf,val in zip(rows,(l.tensor(actor),l.tensor(critic),raw,lp,l.tensor(reward),l.tensor(term),l.tensor(trunc))):buf.append(val)
            obs=exp.obs()
        rows[1].append(l.tensor(obs[1]));loss=l.update(ppo.Batch(*(torch.stack(x) for x in rows)));update+=1
        for group in l.optimizer.param_groups:group["lr"]=min(4e-5,max(1.e-5,group["lr"]))
        exp.done+=n*T;secs=time.perf_counter()-tic;elapsed+=secs
        out={"pack":pack,"method":method,"transitions":exp.done,"updates":update,"stage":exp.stage,"seed":SEED,"elapsed_s":elapsed,"transitions_s":n*T/secs,**loss}
        for k in stats[0]:out[k]=sum(x[k] for x in stats) if k in ("falls","episodes","finished_length_sum") else np.mean([x[k] for x in stats])
        if benchmark:return out
        with log.open("a",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,fieldnames=out); 
            if f.tell()==0:w.writeheader()
            w.writerow(out)
        if exp.done%25000==0 or exp.done==budget:
            s={**l.state(),"new_transitions":exp.done,"updates":update,"elapsed_s":elapsed,"pack":pack,"method":method,"seed":SEED,
               "ppo":dataclasses.asdict(l.config),"environment":exp.snapshot(),"obs":obs,"generator":l._generator.get_state()}
            temp=save.with_suffix(".tmp");torch.save(s,temp);temp.replace(save)
            if exp.done%250000==0 or exp.done==25000 or exp.done==budget:
                checkpoint=policy_path(pack,exp.done,method);torch.save(s,checkpoint.with_suffix(".tmp"));checkpoint.with_suffix(".tmp").replace(checkpoint)
            if exp.done%250000==0 or exp.done==budget:print(pack,method,exp.done,round(elapsed,1),"s",flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--bench",action="store_true");p.add_argument("--threads",type=int,default=8);p.add_argument("--pack",choices=list(SCALE)+["all"],default="all");args=p.parse_args()
    if args.bench:
        benchout=[run("K210","C",2500,threads=args.threads,benchmark=True)]
        writecsv(ROOT/"evidence/throughput_benchmark.csv",benchout);print(benchout[0],flush=True)
    else:
        for pack in SCALE if args.pack=="all" else [args.pack]:
            for method,budget in [("C",1000000),("B",25000)]:run(pack,method,budget,threads=args.threads)

