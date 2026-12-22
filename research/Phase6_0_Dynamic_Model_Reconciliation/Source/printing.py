"""Projected ray parity on actual triangle meshes. No machine profile is implied."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
from geometry import *
from numba import njit
from scipy.ndimage import binary_erosion
@njit
def parity(t,nx,ny,nz):
 g=np.zeros((nx,ny,nz),np.uint8)
 for q in t:
  a,b,c=q[0],q[1],q[2];v=b-a;w=c-a;det=v[1]*w[2]-v[2]*w[1]
  if abs(det)<1e-11:continue
  for j in range(max(0,int(np.ceil(min(a[1],b[1],c[1])))),min(ny,int(max(a[1],b[1],c[1]))+1)):
   for k in range(max(0,int(np.ceil(min(a[2],b[2],c[2])))),min(nz,int(max(a[2],b[2],c[2]))+1)):
    p=((j-a[1])*w[2]-(k-a[2])*w[1])/det;r=((k-a[2])*v[1]-(j-a[1])*v[2])/det
    if p>=0 and r>=0 and p+r<=1:
     i=max(0,int(np.ceil(a[0]+p*v[0]+r*w[0])))
     if i<nx:g[i,j,k]^=1
 for i in range(1,nx):
  for j in range(ny):
   for k in range(nz):g[i,j,k]^=g[i-1,j,k]
 return g
def voxel(t,step):
 lo=t.min((0,1))+.5*step+np.array([.000114,.00031,.00027])
 N=np.ceil((t.max((0,1))-lo)/step).astype(int)+2
 g=parity((t-lo)/step,*N)
 bad=int(g[-1].sum())
 g[:,g[-1].astype(bool)]=0
 return g.astype(bool),lo,bad
def weighted(pts,w,step):
 m=w.sum();x=w@pts/m;d=pts-x
 cov=(d.T*w)@d/m+np.eye(3)*step**2/12
 return x,np.eye(3)*cov.trace()-cov
def run(step=.4,axes=(2,0)):
 a=Assembly();out=[]
 ex={x['id'][6:] for x in a.items if x['id'].startswith('excor_')}
 anchors=np.array([xyz(r) for r in a.parts if r['category']=='fastener' or 'bearing' in r['part']])
 for r in a.parts:
  n=r['part'];l=r['link']
  if r['basis']!='PETG' or n in ex:continue
  t=a.mesh(l,n);vol=float(r['volume_mm3']);mass=float(r['mass_g'])
  g,o,bad=voxel(t,step)
  pts=np.argwhere(g)*step+o
  assert len(pts)>0,n
  center,solid=weighted(pts,np.ones(len(pts)),step)
  near=anchors[np.all((anchors>pts.min(0)-5)&(anchors<pts.max(0)+5),axis=1)]
  reinforce=cKDTree(near).query(pts)[0]<=4 if len(near) else np.zeros(len(pts),bool)
  for ax in axes:
   for mode,wall,cap,fill in [('light',.8,.8,.15),('nom',1.2,.8,.30),('dense',1.6,1.2,.50)]:
    if ax!=2 and mode!='nom':continue
    radii=np.array([wall]*3);radii[ax]=cap
    keep=g
    for k,rad in enumerate(radii):
     sz=[1]*3;sz[k]=1+2*round(rad/step)
     keep=binary_erosion(keep,structure=np.ones(sz,bool))
    core=keep[g]
    w=np.where(core&~reinforce,fill,1.)
    cm,J=weighted(pts,w,step)
    out.append(dict(link=l,part=n,axis='XYZ'[ax],mode=mode,grid_mm=step,wall_mm=wall,cap_mm=cap,infill=fill,
     CAD_g=mass,voxels=len(pts),volume_ratio=len(pts)*step**3/vol,bad_rays=bad,shell_frac=1-core.mean(),
     reinforced_core_frac=(core&reinforce).mean(),g=mass*w.mean(),delta_c_mm=fmt(cm-center),delta_J_per_g=fmt(pack(J-solid))))
 print(step,len(out),max(abs(r['volume_ratio']-1) for r in out),sum(x['bad_rays'] for x in out))
 for m in ('light','nom','dense'):print(m,sum(x['g'] for x in out if x['mode']==m and x['axis']=='Z'))
 write('Checks/Print_'+str(step)+'.csv',out)
if __name__=='__main__':
 run()
 run(.2,(2,))
