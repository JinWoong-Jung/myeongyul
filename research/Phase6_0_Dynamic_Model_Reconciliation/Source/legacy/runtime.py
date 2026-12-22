"""Offline runtime. Native stepping and policy indices exported from Part 6.3.1."""
from pathlib import Path
import sys,os,ctypes as ct,json,csv,time,functools,math,hashlib
from types import SimpleNamespace
S=Path(__file__).resolve().parent;R=S.parent.parent;W=R.parent
I=R/'Inputs';C=R/'Checks';M=R/'Models';T=R/'Runs';G=R/'Graphs'
import importlib.util
if importlib.util.find_spec('mujoco') is None and (W/'p60scratch/packages').exists():
 sys.path.insert(0,str(W/'p60scratch/packages'))
os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1'
import numpy as np,mujoco as mj
from scipy.spatial.transform import Rotation
def rows(f):return list(csv.DictReader(f.open(encoding='utf-8-sig')))
def table(f,rs):
 rs=list(rs);assert rs
 with f.open('w',encoding='utf-8-sig',newline='') as file:
    writer=csv.DictWriter(file,fieldnames=list(dict.fromkeys(k for r in rs for k in r)))
    writer.writeheader();writer.writerows(rs)
def js(f,d):f.write_text(json.dumps(d,indent=2,ensure_ascii=False,default=lambda x:x.tolist()),encoding='utf8')
def load(f):return json.loads(f.read_text(encoding='utf8'))
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
cfg=load(I/'control.json');names=cfg['names'];home=None
with np.load(I/'plant.npz') as z:db=dict(z)
home=db['home']; PH=cfg['params']
def observe(e):
 s=e.sensor;g=e.layout.sensor
 w,x,y,z=s[:,g['imu_quat']].T
 gravity=-np.stack((2*(x*z-w*y),2*(y*z+w*x),1-2*(x*x+y*y)),1)
 d=e.states;v=d[:,1+e.m.nq:]
 return SimpleNamespace(gyro=s[:,g['gyro']],yaw=np.arctan2(2*(x*y+w*z),1-2*(y*y+z*z)),gravity=gravity,
     joint_pos=d[:,1+db['q']],joint_vel=v[:,db['v']],base_height=d[:,3],
     foot_pos=np.stack([s[:,g[k+'_pos']] for k in 'lr'],1),foot_vel=np.stack([s[:,g[k+'_linvel']] for k in 'lr'],1))
@functools.lru_cache(None)
def actor():
 import torch
 torch.set_num_threads(1)
 pol=torch.jit.load(str(I/'pathB_5000k_actor.pt'),map_location='cpu').eval()
 @torch.inference_mode()
 def infer(obs):return pol(torch.from_numpy(obs.astype(np.float32))).numpy().astype(float)
 return infer
def model(tag):
 a=mj.MjModel.from_xml_path(str(M/(tag+'.xml')))
 mj.mj_setConst(a,mj.MjData(a));return a
class Base:
 def __init__(self,pack,models,selection):
    assert mj.__version__=='3.14.0' and sys.platform=='win32'
    self.models=models;self.m=m=models[0];self.pack=pack
    self.select=np.array(selection,int);self.n=n=len(selection);self.threads=min(int(os.getenv('P4_THREADS','8')),n)
    self.datas=[mj.MjData(models[i]) for i in selection];self.probes=[mj.MjData(m) for _ in selection]
    self.lib=ct.CDLL(str(S/getattr(self,'dll','physics631.dll')))
    bind=self.lib.bind_mj;bind.argtypes=[ct.c_wchar_p];assert bind(str(Path(mj.__file__).parent/'mujoco.dll'))
    self.fn=self.lib.advance;self.fn.argtypes=[ct.c_int,ct.c_int]+[ct.c_void_p]*17+[ct.c_int];self.fn.restype=None
    self._ms=np.array([models[i]._address for i in selection],np.uintp)
    self._ds=np.array([d._address for d in self.datas],np.uintp);self._ps=np.array([d._address for d in self.probes],np.uintp)
    for k in ('home','lim','idx','legacy'):setattr(self,k,np.ascontiguousarray(db[k]))
    self.grid,self.hold,self.free=[np.ascontiguousarray(db[pack+k]) for k in ('grid','hold','free')]
    self.layout=SimpleNamespace(sensor={m.sensor(i).name:slice(int(a),int(a+d)) for i,(a,d) in enumerate(zip(m.sensor_adr,m.sensor_dim))},qpos=db['q'])
    for a in models:
        assert (a.nq,a.nv,a.nsensordata,a.nbody,a.ngeom)==(m.nq,m.nv,m.nsensordata,m.nbody,m.ngeom)
        assert all(a.joint(k).qposadr[0]==ix for k,ix in zip(names,db['q']))
    self.par=np.tile([1.,1,1,1,1,0,0,0,1,0,0,0],(n,1))
    self.mem=np.zeros((n,39));self.states=np.zeros((n,1+m.nq+m.nv));self.sensor=np.zeros((n,m.nsensordata));self.f=np.zeros((n,113))
    self.width=m.nq+7*13+3+9+2+1+1+m.nsensordata+13*12+3
    self.starts=[SimpleNamespace(qpos=db['start']) for _ in models]
    self.reset(np.arange(n),selection)
