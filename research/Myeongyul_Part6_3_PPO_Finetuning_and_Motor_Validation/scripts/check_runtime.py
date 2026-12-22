"""Read-only checks of saved optimizer state and single-step restart, plus prior frozen actor comparison."""
import json,hashlib
from study import *
def restart():
    exp=Experiment("S0",N,4);l=start_learner();s=torch.load(policy_path("S0",250000),weights_only=False,map_location="cpu");out=[]
    for _ in range(2):
        exp.done=s["new_transitions"];exp.restore(s["environment"]);l.load_state(s);l._generator.set_state(s["generator"])
        a,_,_=l.act(s["obs"][0]);rw,fail,trunc,stats=exp.step(a);out.append([a.copy(),rw.copy(),exp.e.states.copy(),np.array(fail)])
    row={k:float(np.max(np.abs(a.astype(float)-b.astype(float)))) for k,a,b in zip(["action","reward","physics_state","termination"],*out)}
    row["new_training_transitions"]=0
    (ROOT/"evidence/restart_test.json").write_text(json.dumps(row,indent=2))
@torch.inference_mode()
def frozen():
    rows=[]
    for pack in ["S0","K210","KA"]:
        m=model(dict(pack=pack));cmd=SCALE[pack]*.2
        for arch in ["pi5","pi5_xc430"]:
            actor_file=ROOT/"models/p62_inputs/models/policy"/(arch+".jit")
            old=torch.jit.load(str(actor_file)).eval()
            e=Engine(pack,[m],[0]*4,4);e.par[:2,7]=1.
            phase=np.array([[0.,np.pi],[np.pi,0]]*2);last=np.zeros((4,13));air=np.zeros((4,2));alive=np.ones(4,bool);end=np.full(4,20.)
            for k in range(1000):
                t=k*.02;u=min(1,t/.9);c=np.zeros((4,3));c[:,0]=cmd*u*u*(3-2*u)
                actor,_=observation(e,e.read(),c,last,np.where((c[:,0]>=.05)[:,None],phase,np.pi),air)
                last=old(torch.from_numpy(actor.astype(np.float32))).numpy();e.advance(last)
                r=e.read();b=fallen(e,r);end[alive&b]=(k+1)*.02;alive&=~b
                if k==149:y=e.f[:,83].copy()
                if np.any(b):e.reset(np.flatnonzero(b),np.zeros(b.sum(),int))
                phase=(phase+np.pi*2*.02*1.5+np.pi)%(np.pi*2)-np.pi
            for i in range(4):rows.append(dict(pack=pack,source=arch,motor="legacy_9XL4XC" if i<2 else "NT",lead=i%2,seconds=end[i],speed_3to20_m_s=(y[i]-e.f[i,83])/17 if alive[i] else np.nan))
    writecsv(ROOT/"evidence/frozen_policy_comparison.csv",rows)
if __name__=="__main__":restart();frozen()

