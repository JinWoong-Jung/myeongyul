"""Inertial ledger uses kg, m, rad. All moments about own COM in neutral world axes."""
from runtime import *
from xml.etree import ElementTree as ET
def pa(v):return np.eye(3)*(v@v)-np.outer(v,v)
def add(parts):
 w=sum(g[0] for g in parts);c=sum(m*p for m,p,J in parts)/w
 J=sum(K+m*pa(p-c)for m,p,K in parts)
 return w,c,J
def group(a,d,i):
 r=d.ximat[i].reshape(3,3)
 return a.body_mass[i],d.xipos[i].copy(),r@np.diag(a.body_inertia[i])@r.T
def state(a):
 d=mj.MjData(a);mj.mj_forward(a,d);return d
def install(a,d,i,g):
 w,c,J=g;r=d.xmat[i].reshape(3,3);e,u=np.linalg.eigh(r.T@J@r)
 assert 0<e[0] and e[2]<e[0]+e[1]
 if np.linalg.det(u)<0:u[:,0]*=-1
 a.body_mass[i]=w;a.body_ipos[i]=r.T@(c-d.xpos[i]);a.body_inertia[i]=e;a.body_iquat[i]=np.roll(Rotation.from_matrix(u).as_quat(),1)
def line(key,link,g):
 w,p,J=g
 return dict(model=key,body=link,g=w*1000,x_mm=p[0]*1000,y_mm=p[1]*1000,z_mm=p[2]*1000,**dict(zip('Ixx Iyy Izz Ixy Ixz Iyz'.split(),J[[0,1,2,0,0,1],[0,1,2,1,2,2]])))
