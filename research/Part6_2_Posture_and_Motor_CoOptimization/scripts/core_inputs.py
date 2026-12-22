"""Shared methods from Part 6.1 model_inputs.py. Input files resolve relative to this package."""
import csv,json,os,sys
from pathlib import Path
import xml.etree.ElementTree as ET
from functools import lru_cache
from itertools import product
ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/"models/policy"
P5=ROOT/"evidence/mass_input"
local_libs=ROOT.parent/"p60scratch/packages"
if local_libs.exists():sys.path.insert(0,str(local_libs))
os.environ["OMP_NUM_THREADS"]="1"
os.environ["OPENBLAS_NUM_THREADS"]="1"
import numpy as np
import mujoco as mj
def readcsv(p):
    with open(p,encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def writecsv(path,rows):
    if len(rows)==0: return
    with open(path,"w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        w.writeheader()
        w.writerows(rows)

audit=json.loads((ROOT/"evidence/runtime.json").read_text())
names=audit["names"]
home=np.asarray(audit["home"])
dt=.002

def pa(v):
    return np.dot(v,v)*np.eye(3)-np.outer(v,v)

def tensor(m,i):
    r=np.zeros(9)
    mj.mju_quat2Mat(r,m.body_iquat[i])
    r=r.reshape(3,3)
    return (r*m.body_inertia[i])@r.T

def pointmass(m,body,entries):
    i=m.body(body).id
    mass=m.body_mass[i]
    c=m.body_ipos[i].copy()
    total=mass+sum(t[0] for t in entries)
    center=(mass*c+sum(w*p for w,p,_ in entries))/total
    mat=tensor(m,i)+mass*pa(c-center)+sum(w*pa(p-center)+I for w,p,I in entries)
    eig,rot=np.linalg.eigh(mat)
    assert eig[0]>0 and eig[0]+eig[1]>=eig[2]-1e-12
    if np.linalg.det(rot)<0: rot[:,0]*=-1
    mj.mju_mat2Quat(m.body_iquat[i],rot.flatten())
    m.body_mass[i],m.body_ipos[i],m.body_inertia[i]=total,center,eig

def addresses(m):
    j=np.array([m.joint(n).id for n in names])
    return m.jnt_qposadr[j],m.jnt_dofadr[j],np.array([m.actuator(n).id for n in names]),m.jnt_range[j]

def initial(m):
    d=mj.MjData(m)
    q,_,_,_=addresses(m)
    d.qpos[:7]=home[:7]
    d.qpos[q]=home[7:]
    mj.mj_kinematics(m,d)
    corners=[m.site(f"{s}_sole_corner_{i}").id for s,i in product("lr",range(4))]
    d.qpos[2]-=d.site_xpos[corners,2].min()
    mj.mj_forward(m,d)
    return d


