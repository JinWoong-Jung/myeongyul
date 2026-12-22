"""O-19 offline clearance observer. Never adds constraints to the regression plant."""
from build import *
from common import names
from printing import parity
from scipy.spatial import ConvexHull
class Monitor:
 def __init__(self):
  self.m=model('M3');self.d=mj.MjData(self.m);mj.mj_forward(self.m,self.d)
  self.ref=self.d.xpos.copy()
  a=Assembly();meshes=[];bs=[];self.parts=[];self.tris={};self.groups=[]
  for side in 'lr':
   ids=[];self.groups.append(ids)
   for l in [side+'_'+k for k in ('shank','ankle','foot')]:
    g=[]
    for row in a.parts:
     if row['link']!=l or row['category'] not in ('structure','servo') or float(row['mass_g'])<.5:continue
     n=row['part'];t=a.mesh(l,n);k=len(self.parts)
     v=np.unique(t.reshape(-1,3),axis=0);pts=v[ConvexHull(v).vertices]
     self.tris[n]=t;self.parts.append((n,l));ids.append(k)
     meshes.append(f'<mesh name="m{k}" vertex="{fmt(.001*pts)}"/>')
     g.append(f'<geom name="p{k}" type="mesh" mesh="m{k}"/>')
    bs.append(f'<body name="{l}" mocap="true">'+''.join(g)+'</body>')
  xml='<mujoco><compiler inertiafromgeom="true"/><asset>'+''.join(meshes)+'</asset><worldbody>'+''.join(bs)+'</worldbody></mujoco>'
  (M/'O19_clearance_only.xml').write_text(xml)
  self.mc=mj.MjModel.from_xml_string(xml);self.c=mj.MjData(self.mc)
  self.ind=[self.m.body(self.mc.body(k).name).id for k in range(1,self.mc.nbody)]
  self.old=[[self.m.geom('cad_'+s+'_'+k).id for k in ['heel','toe','print','motor_mount','idler_mount']] for s in 'lr']
  self.radius=self.mc.geom_rbound;self.i,self.j=np.array([(i,j)for i in self.groups[0] for j in self.groups[1]]).T
  self.nonfoot=np.array([not any(self.parts[k][1].endswith('foot') for k in (i,j))for i,j in zip(self.i,self.j)])
  self.fids=[int(self.m.joint(k).qposadr[0]) for k in names]
  self.ix=[self.m.body(s+'_ankle').id for s in 'lr']
 def move(self,q):
  m,d,c=self.m,self.d,self.c
  d.qpos[:]=m.qpos0;d.qpos[self.fids]=q[self.fids];mj.mj_kinematics(m,d)
  c.mocap_quat[:]=d.xquat[self.ind]
  c.mocap_pos[:]=d.xpos[self.ind]-np.einsum('nij,nj->ni',d.xmat[self.ind].reshape(-1,3,3),self.ref[self.ind])
  mj.mj_kinematics(self.mc,c)
 def measure(self,q):
  self.move(q);c=self.c;d=self.d
  dist=mj.mj_geomDistance
  old=min(dist(self.m,d,i,j,.25,None) for i in self.old[0] for j in self.old[1])
  lb=np.linalg.norm(c.geom_xpos[self.i]-c.geom_xpos[self.j],axis=1)-self.radius[self.i]-self.radius[self.j]
  whole=legs=.4;pi=pl=-1
  for k in lb.argsort():
   if lb[k]>max(whole,legs):break
   if lb[k]>(legs if self.nonfoot[k] else whole):continue
   v=dist(self.mc,c,self.i[k],self.j[k],.5,None)
   if v<whole:whole=v;pi=k
   if self.nonfoot[k] and v<legs:legs=v;pl=k
  def pair(k):return self.parts[self.i[k]][0]+' / '+self.parts[self.j[k]][0]
  return dict(legacy_mm=old*1000,hull_mm=whole*1000,hull_pair=pair(pi),leg_mm=legs*1000,leg_pair=pair(pl),
   ankle_distance_mm=np.linalg.norm(d.xpos[self.ix[0]]-d.xpos[self.ix[1]])*1000)
 def pose(self,a,b,knee=0,pitch=0,counter=True):
  q=self.m.qpos0.copy()
  for s,v in zip('lr',[a,b]):
   for k,w in [('hip_roll',v),('ankle_roll',-v if counter else 0),('knee',knee),('hip_pitch',pitch),('ankle_pitch',-knee-pitch)]:
    q[int(self.m.joint(s+'_'+k).qposadr[0])]=np.deg2rad(w)
  return q
 def overlap(self,step):
  # All selected nonconvex hardware, odd rays excluded independently.
  placed={}
  for n,l in self.parts:
   i=self.m.body(l).id;R=self.d.xmat[i].reshape(3,3)
   placed[n]=(self.tris[n]-1000*self.ref[i])@R.T+1000*self.d.xpos[i]
  res=[]
  for a in self.groups[0]:
   for b in self.groups[1]:
    n=self.parts[a][0];m=self.parts[b][0];p=placed[n];q=placed[m]
    lo=np.maximum(p.min((0,1)),q.min((0,1)));hi=np.minimum(p.max((0,1)),q.max((0,1)))
    if np.any(lo>=hi):continue
    lo[0]=min(p[:,:,0].min(),q[:,:,0].min());hi[0]=max(p[:,:,0].max(),q[:,:,0].max())
    lo+=step*np.array([.50113,.50321,.50083]);N=np.ceil((hi-lo)/step).astype(int)+1
    r=parity((p-lo)/step,*N);s=parity((q-lo)/step,*N)
    bad=(r[-1]|s[-1]).astype(bool);inter=r&s;inter[:,bad]=0
    res.append(dict(left=n,right=m,res_mm=step,overlap_mm3=step**3*int(inter.sum()),bad_rays=bad.sum()))
  return res
def run():
 a=Monitor();z=[]
 for tag,k,p,counter in [('straight',0,0,True),('flex',40,-20,True),('no_counter',0,0,False),('one_side',0,0,True)]:
  for t in np.arange(-14,18.1,.25):
   u=t if tag!='one_side' else 0
   z.append(dict(series=tag,L=t,R=u,knee=k,pitch=p,**a.measure(a.pose(t,u,k,p,counter))))
  arr=[r for r in z if r['series']==tag]
  print(tag,[(k,next((r['L']for r in arr if r[k]<=0),None))for k in ['legacy_mm','leg_mm','hull_mm']])
 write('Checks/O19_Sweep.csv',z)
 print('14',a.measure(a.pose(14,14)))
 o=a.overlap(.4)+a.overlap(.2)
 print('overlap',[(r['left'],r['right'],round(r['overlap_mm3'],1))for r in o if r['res_mm']==.2 and r['overlap_mm3']>5])
 write('Checks/O19_Voxels.csv',o)
 v=json.loads((D/'verify_5A8_20261215_220736.json').read_text(encoding='utf-8-sig'))
 raw=next(x for x in v['combo']['poses'] if x['pose']=='wide_stance')
 write('Checks/O19_Inventor.csv',raw['new_or_grown'])
 rr=[]
 for f in ('batch_001.csv','batch_005.csv','batch_003.csv','batch_007.csv'):
  for r in read(root/'Logs'/f):
   if r['model']!='M3':continue
   q=np.load(root/r['trace'])['pose']
   result=[a.measure(u) for u in q]
   b={k:np.array([h[k]for h in result])for k in ['legacy_mm','leg_mm','hull_mm','ankle_distance_mm']}
   j=b['leg_mm'].argmin()
   rr.append(dict(id=r['id'],lead=r['lead'],speed=r['requested'],scene=r['scenario'],samples=len(q),min_leg_mm=b['leg_mm'][j],pair=result[j]['leg_pair'],sample_time_s=.018+.02*j,
      min_hull_mm=min(b['hull_mm']),min_old_mm=min(b['legacy_mm']),min_ankle_axis_mm=min(b['ankle_distance_mm']),n_leg_under10=sum(b['leg_mm']<10),
      n_old_under10=sum(b['legacy_mm']<10),n_hull_hit=sum(b['hull_mm']<=0),max_both_in_deg=np.rad2deg(np.minimum(q[:,a.fids[2]],q[:,a.fids[8]]).max()),
      L_min_deg=np.rad2deg(q[:,a.fids[2]].min()),L_max_deg=np.rad2deg(q[:,a.fids[2]].max()),R_min_deg=np.rad2deg(q[:,a.fids[8]].min()),R_max_deg=np.rad2deg(q[:,a.fids[8]].max())))
   np.savez_compressed(root/'Logs'/(r['id']+'_gaps.npz'),**b)
   write('Checks/O19_Walking.csv',rr)
 print(len(rr),min(x['min_leg_mm'] for x in rr),min(x['min_hull_mm']for x in rr))
if __name__=='__main__':run()
