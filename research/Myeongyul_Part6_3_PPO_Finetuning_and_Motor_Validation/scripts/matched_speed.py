"""Independent action-command calibration; no PPO updates. Original fixed-command test stays immutable."""
import argparse,json
import evaluate as ev
from engine import *
from model62 import writecsv
import pandas as pd
CAL_SEED=71017
TEST=[81031,81047]
GRID=np.array([.025,.055,.085,.12,.16,.20,.24,.28,.32,.36,.39,.41,.43,.45,.48,.50])
@torch.inference_mode()
def grid(pack,step,cmds):
    m=model(dict(pack=pack));rng=np.random.default_rng(CAL_SEED);f=np.repeat(cmds,2);n=len(f)
    e=Engine(pack,[m],np.zeros(n,int),min(8,n));e.reset(np.arange(n),np.zeros(n,int),np.tile(np.radians(rng.uniform(-.05,.05,13)),(n,1)))
    phase=np.tile([[0.,np.pi],[np.pi,0]],(len(cmds),1));last=np.zeros((n,13));air=np.zeros((n,2));alive=np.ones(n,bool);p=policy(pack,step);alive_s=np.full(n,20.)
    for k in range(1000):
        t=k*.02;u=min(1,t/.9);c=np.zeros((n,3));c[:,0]=f*(u*u*(3-2*u))
        obs,_=observation(e,e.read(),c,last,np.where((c[:,0]>=.05)[:,None],phase,np.pi),air)
        last=p(obs);e.advance(last);r=e.read();bad=ev.fallen_now(e,r);alive_s[alive&bad]=(k+1)*.02;alive&=~bad
        if k==149:start=e.f[:,83].copy()
        if np.any(bad):e.reset(np.flatnonzero(bad),np.zeros(bad.sum(),int))
        phase=(phase+2*np.pi*.02*1.5+np.pi)%(2*np.pi)-np.pi
        if k<149 and not np.any(alive):return [(v,l,np.nan,alive_s[2*i+l]) for i,v in enumerate(cmds) for l in (0,1)]
    v=(start-e.f[:,83])/17.
    return [(v0,l,float(v[2*i+l]) if alive[2*i+l] else np.nan,alive_s[2*i+l]) for i,v0 in enumerate(cmds) for l in (0,1)]
def choose(pack,step):
    rows=grid(pack,step,GRID)
    def map_commands(rows):
        data=pd.DataFrame(rows,columns=["cmd","lead","speed","survival"]).groupby("cmd").agg(v=("speed","mean"),count=("speed","count"))
        data=data[data["count"]==2].reset_index();out={}
        for target in [.05,.1,.15,.2]:
            if data.empty:continue
            # Nearest adequate common-lead action, or interpolate within a local bracket. Never extrapolate.
            best=data.iloc[(data.v-target).abs().argmin()];cmd=best.cmd;span=np.inf
            for a,b in zip(data.itertuples(),data.iloc[1:].itertuples()):
                if a.v<=target<=b.v and b.v>a.v and b.cmd-a.cmd<=.09:
                    if abs((a.cmd+b.cmd)/2-best.cmd)<span:
                        span=abs((a.cmd+b.cmd)/2-best.cmd);cmd=a.cmd+(target-a.v)/(b.v-a.v)*(b.cmd-a.cmd)
            out[target]=round(float(cmd),5)
        return out
    locked=map_commands(rows)
    if locked:
        exact=grid(pack,step,np.array(sorted(set(locked.values()))));rows+=exact
        locked=map_commands(rows)
    writecsv(ROOT/"evidence"/f"command_calibration_{pack}_{step}.csv",[dict(pack=pack,step=step,seed=CAL_SEED,command=a,lead=b,measured_m_s=c,survival_s=d) for a,b,c,d in rows])
    return locked
def run(pack):
    ev.CACHE=TMP/"calibrated";ev.CACHE.mkdir(exist_ok=True)
    sels=json.loads((ROOT/"configs"/f"selection_{pack}.json").read_text())
    for step in dict.fromkeys([sels["selected"],sels["best_trained"]]):
        locked=choose(pack,step);(ROOT/"configs"/f"commands_{pack}_{step}.json").write_text(json.dumps(locked,indent=2))
        if not locked:continue
        tasks=[]
        design=[("straight",g,m) for m in ("min","rep","max") for g in (.05,.1,.15,.2)]+[(s,.2,"rep") for s in ("small","large","stop")]
        if step!=sels["selected"]:design=[("straight",.2,"rep")]
        for scene,g,m in design:
            for seed in TEST:
                for lead in (0,1):
                    c=dict(scene=scene,goal=g,mass=m,cond="nominal",lead=lead,seed=seed,split="calibrated",pack=pack,step=step,method="C",internal_override=locked[g])
                    if not ev.valid_record(ev.identity(c)):tasks.append(c)
        if tasks:
            predict=policy(pack,step)
            for i in range(0,len(tasks),8):
                chunk=tasks[i:i+8]
                # Split only to archive physical waveforms for leg loads at matched speeds and disturbances.
                store=[c for c in chunk if c["seed"]==TEST[0] and c["lead"]==0 and c["goal"]==.2];spare=[c for c in chunk if c not in store]
                if store:ev.batch(store,predict,True)
                if spare:ev.batch(spare,predict)
    print("calibrated",pack,flush=True)
if __name__=="__main__":
    import sys
    for p in sys.argv[1:] or SCALE:run(p)

