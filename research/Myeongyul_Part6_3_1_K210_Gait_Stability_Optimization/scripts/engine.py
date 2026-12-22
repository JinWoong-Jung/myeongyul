"""Persistent MuJoCo data, 500 Hz servo, 50 Hz policy. Same native stepper for learning, tests and traces."""
import ctypes as ct
import dataclasses
import os
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
WS=ROOT.parent
P62=WS/"Part6_2_Posture_and_Motor_CoOptimization"
TEAM=WS/"p60scratch/orig/skku-mascot-v0"
TMP=WS/"p631scratch"
sys.dont_write_bytecode=True
os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["OMP_NUM_THREADS"]="1"
snapshot=ROOT/"models/p62_inputs"
baseline=snapshot if (snapshot/"evidence/mass_input/data/link_inertial.csv").is_file() else P62
bundled_team=ROOT/"scripts/team"
team_source=bundled_team if (bundled_team/"sim/walk/train.py").is_file() else TEAM
runtime=WS/"p60scratch/packages"
sys.path[:0]=[str(baseline/"scripts"),str(team_source)]+([str(runtime)] if runtime.is_dir() else [])
P62=baseline
import model62 as mod
from model62 import np,mj,model,envelope,home,names,addresses,initial
from replay62 import bench
import torch
from sim.walk import model as wm,sense,rewards,ppo,train
from sim.walk.gait import clock
torch.set_num_threads(1)
SEED=63117
ORIGINAL=ROOT/"checkpoints/COMMON_0000000.pt"
if not ORIGINAL.is_file():ORIGINAL=TEAM/"out/walk/pi5_xc430/checkpoint.pt"
SCALE={"S0":2.25,"K210":2.11,"KA":2.07}
THRESHOLD=1e-5
for folder in "configs scripts models checkpoints training_logs data figures videos evidence handoff".split():
    (ROOT/folder).mkdir(exist_ok=True)
TMP.mkdir(exist_ok=True)
class Engine:
    def __init__(self,pack,models,selection,threads=8):
        self.pack=pack;self.models=models;self.m=models[0];m=self.m
        self.select=np.array(selection,int);self.n=len(selection);self.threads=min(threads,self.n)
        self.datas=[initial(models[i]) for i in selection];self.probes=[mj.MjData(m) for i in selection]
        self.lib=ct.CDLL(str(TMP/"physics631.dll"))
        bind=self.lib.bind_mj;bind.argtypes=[ct.c_wchar_p];assert bind(str(Path(mj.__file__).parent/"mujoco.dll"))
        self.fn=self.lib.advance;self.fn.argtypes=[ct.c_int,ct.c_int]+[ct.c_void_p]*17+[ct.c_int];self.fn.restype=None
        self._ms=np.array([models[i]._address for i in selection],np.uintp)
        self._ds=np.array([d._address for d in self.datas],np.uintp);self._ps=np.array([d._address for d in self.probes],np.uintp)
        q,v,act,lim=addresses(m);self.home=np.ascontiguousarray(home[7:]);self.lim=np.ascontiguousarray(lim)
        j=np.array([m.joint(name).id for name in names]);a=[m.actuator("gesture_"+s).id for s in "LR"];aj=m.actuator_trnid[a,0]
        addr=lambda key:int(m.sensor_adr[m.sensor(key).id])
        self.idx=np.asarray([*q,*v,*act,*j,*m.jnt_bodyid[j],*m.jnt_qposadr[aj],*m.jnt_dofadr[aj],*a,
                *[m.geom("cad_"+s+"_"+k).id for s in "lr" for k in ("heel","toe","print","motor_mount","idler_mount")],
                *[addr(f"cad_gap_{i}") for i in range(25)],*[addr(f"cad_hit_{i}") for i in range(25)],
                *[addr(s+"_floor_force")+2 for s in "lr"],*[m.geom(s+"_sole").id for s in "lr"],m.geom("floor").id,
                m.body("torso").id,m.body_rootid[m.body("torso").id],m.site("imu").id],np.int32)
        self.grid,self.hold,self.free=map(np.ascontiguousarray,envelope(pack))
        l=bench(m,"pi5_xc430","nominal");self.legacy=np.ascontiguousarray(np.stack(l[:3],axis=1))
        self.layout=dataclasses.replace(wm.layout(m),joint_names=tuple(names),qpos=q,dofs=v,joint_low=lim[:,0],joint_high=lim[:,1])
        self.par=np.tile([1.,1,1,1,1,0,0,0,1,0,0,0],(self.n,1))
        self.mem=np.zeros((self.n,39));self.states=np.zeros((self.n,1+m.nq+m.nv));self.sensor=np.zeros((self.n,m.nsensordata));self.f=np.zeros((self.n,113))
        self.width=m.nq+7*13+3+9+2+1+1+m.nsensordata+13*12+3
        self.starts=[initial(mo) for mo in models]
        self.reset(np.arange(self.n),selection)
    def reset(self,rows,selection,jitter=None):
        for pos,(row,mi) in enumerate(zip(rows,selection)):
            mi=int(mi);m=self.models[mi];d=self.datas[row];src=self.starts[mi]
            self.select[row]=mi;self._ms[row]=m._address
            mj.mj_resetData(m,d);d.qpos[:]=src.qpos
            if jitter is not None:d.qpos[self.layout.qpos]+=jitter[pos]
            mj.mj_forward(m,d);self.sensor[row]=d.sensordata;self.states[row]=np.r_[0.,d.qpos,d.qvel]
            self.mem[row]=0.;self.mem[row,:13]=self.home;self.f[row]=0.;self.f[row,82:85]=d.subtree_com[0]
    def read(self):
        return sense.read(self.layout,self.states,self.sensor)
    def advance(self,actions,trace=False):
        actions=np.ascontiguousarray(actions,np.float64)
        arr=np.empty((self.n,10,self.width),np.float32) if trace else None
        arrays=(self._ms,self._ds,self._ps,self.idx,self.home,self.lim,self.grid,self.hold,self.free,self.legacy,
                actions,self.par,self.mem,self.states,self.sensor,self.f,arr)
        self.fn(self.n,self.threads,*[a.ctypes.data if a is not None else None for a in arrays],self.width)
        return arr
    def unpack(self,x):
        sizes={"qpos":self.m.nq,"q":13,"dq":13,"raw":13,"applied":13,"lower":13,"upper":13,"target":13,"com":3,"rot":9,
               "grf":2,"gap":1,"hit":1,"sensor":self.m.nsensordata,"joint_wrench_anchor_axis":156,"slip":2,"transmission_error":1}
        out={};start=0
        for key,num in sizes.items():
            out[key]=x[...,start:start+num];start+=num
        assert start==x.shape[-1];return out

def policy_path(pack,step,method="C"):
    return ORIGINAL if step==0 else ROOT/"checkpoints"/f"{pack}_{method}_{step:07d}.pt"
def policy(pack,step,method="C"):
    if step==0:
        actor=torch.jit.load(str(P62/"models/policy/pi5_xc430.jit")).eval()
        @torch.inference_mode()
        def predict(obs):return actor(torch.from_numpy(obs.astype(np.float32))).numpy().astype(float)
        return predict
    state=torch.load(policy_path(pack,step,method),weights_only=False,map_location="cpu")
    learner=ppo.Learner(ppo.PPOConfig(**state["ppo"]));learner.load_state(state)
    return learner.act_mean

def observation(e,r,cmd,last,phase,air,noise=None):
    ep=sense.Episode(cmd,last,phase,e.mem[:,26:],r.contact,air,e.par[:,5])
    actor=sense.actor_observation(r,ep,e.home,noise)
    critic=sense.critic_observation(actor,r,ep,e.home,noise)
    return np.nan_to_num(actor).clip(-100,100),np.nan_to_num(critic).clip(-100,100)

def fallen(e,r):
    return (-r.gravity[:,2]<np.cos(np.pi/6))|(r.base_height<home[2]-.08)|(abs(e.states[:,1+e.m.nq:]).max(1)>=100)|(~np.isfinite(e.states).all(1))
