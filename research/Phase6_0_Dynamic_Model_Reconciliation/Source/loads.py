"""500 Hz application-point reaction data. Augmented output never enters the measurement driver."""
from study import *
from build import native
from geometry import fmt,pack
D=R/'Load_Handoff'
class Recorder(SensorEngine):
 dll='loads.dll'
 layout2={'vel21':21,'acc21':21,'tau21':21,'other':27,'count':1,'contacts':176,'residual':6}
 def __init__(self,*args):
  super().__init__(*args)
  self.old=self.width;self.width+=sum(self.layout2.values())
 def unpack(self,x):
  out=super().unpack(x[...,:self.old])
  i=self.old
  for k,v in self.layout2.items():out[k]=x[...,i:i+v];i+=v
  return out
class Loader(Study):
 EngineType=Recorder
 def evaluate(self,step,alive,fail,r,phase,kg):
  super().evaluate(step,alive,fail,r,phase,kg)
  if step==0:self.log=[]
  self.log.append({k:self.last[k].copy() for k in list(Recorder.layout2)+['qpos','grf','applied','dq','joint_wrench_anchor_axis']})
 def score(self,i,row,save):
  super().score(i,row,save)
  count=int(round(row['duration']*500))
  key=row['id'];m=self.e.models[self.select[i]]
  z={k:np.concatenate([t[k][i] for t in self.log])[:count] for k in self.log[0]}
  assert z['count'].max()<=16
  axes=names+['gesture_L','gesture_R'];points=axes+['neck']
  adr=[int(m.joint(n).dofadr[0]) for n in axes]
  assert [m.body(k).name for k in [3,4,5]]==['head','arm_L','arm_R']
  w=z['joint_wrench_anchor_axis'].reshape(-1,13,12)
  extra=z['other'].reshape(-1,3,9)[:,[1,2,0]]
  ft=np.concatenate((w[:,:,:9],extra),1)
  tm=.002*np.arange(count)
  b=dict(time_s=tm,joints=axes,locations=points,qpos=z['qpos'],qvel=z['vel21'],qacc=z['acc21'],tau_Nm=z['tau21'][:,adr],
       dq_rad_s=z['vel21'][:,adr],ddq_rad_s2=z['acc21'][:,adr],F_N=ft[:,:,:3],M_Nm=ft[:,:,3:6],application_m=ft[:,:,6:9],axis13=w[:,:,9:12])
  assert np.max(np.abs(b['tau_Nm'][:,:13]-z['applied']))<1e-4
  assert np.max(np.abs(b['dq_rad_s'][:,:13]-z['dq']))<1e-4
  con=z['contacts'].reshape(count,16,11);ix=np.arange(16)[None,:]<z['count']
  a=con[ix];j=np.where(ix)[0];floor=m.geom('floor').id
  fid=[m.geom(x+'_sole').id for x in 'lr']
  b.update(contact_tick=j,geom01=a[:,:2].astype(int),contact_pos_m=a[:,2:5],F_on_geom1_N=a[:,5:8],M_on_geom1_Nm=a[:,8:11],
           geom_names=np.array([m.geom(k).name for k in range(m.ngeom)]),foot_geoms=fid,floor_geom=floor)
  grf=np.zeros((count,2,3))
  for f,g in enumerate(fid):
   sign=((a[:,0]==floor)&(a[:,1]==g)).astype(int)-((a[:,1]==floor)&(a[:,0]==g)).astype(int)
   np.add.at(grf[:,f],j,a[:,5:8]*sign[:,None])
  err=np.max(abs(grf[:,:,2]-z['grf']))
  b['grf_N']=grf
  assert np.min(grf[:,:,2])>=-1e-4
  assert np.mean(ft[:,15,2])>0
  np.savez_compressed(D/(key+'.npz'),**b)
  # Accessible dense exports for joint dofs + vectors, contact rows indexed by simulation tick.
  for file,nms,arr in [('axes',axes,[('tau_Nm',b['tau_Nm']),('dq_rad_s',b['dq_rad_s']),('ddq_rad_s2',b['ddq_rad_s2'])]),('wrench',points,[(u,ft[:,:,k]) for k,u in enumerate(['Fx','Fy','Fz','Mx','My','Mz','x','y','z'])]),('feet',['L','R'],[(u,grf[:,:,k]) for k,u in enumerate(['Fx','Fy','Fz'])])]:
   np.savetxt(D/(key+'_'+file+'.csv'),np.column_stack([tm]+[v for u,v in arr]),delimiter=',',fmt='%.8g',
     header='time_s,'+','.join(n+'_'+u for u,v in arr for n in nms),comments='')
  np.savetxt(D/(key+'_contacts.csv'),np.column_stack([tm[j],a]),delimiter=',',fmt='%.8g',comments='',header='time_s,geom0,geom1,x,y,z,Fx1,Fy1,Fz1,Mx1,My1,Mz1')
  peaks=[]
  windows=[('active',0,36)]+[('restart'+str(h),h,h+2) for h in [10,20,30]]
  if not row['complete']:windows.append(('last_500ms',max(0,row['duration']-.5),row['duration']))
  for window,low,hi in windows:
   ids=np.flatnonzero((tm>=low)&(tm<hi))
   if not len(ids):continue
   for k,n in enumerate(points):
    for typ,a0 in [('F_N',b['F_N'][:,k]),('M_Nm',b['M_Nm'][:,k]),('tau_Nm',b['tau_Nm'][:,k:k+1] if k<15 else None)]:
     if a0 is None:continue
     v=np.linalg.norm(a0[ids],axis=1);it=ids[v.argmax()]
     peaks.append(dict(case=key,window=window,from_s=tm[ids[0]],to_s=tm[ids[-1]],part=n,metric=typ,max_norm=v.max(),time_s=tm[it],
       F_N=fmt(ft[it,k,:3]),M_Nm=fmt(ft[it,k,3:6]),at_m=fmt(ft[it,k,6:9]),tau_Nm=b['tau_Nm'][it,k] if k<15 else '',GRF_L_R_N=fmt(grf[it])))
  write(D/(key+'_peak.csv'),peaks)
  row.update(steps500=count,n_contact=len(j),peak_ncon=z['count'].max(),root_residual_max=abs(z['residual']).max(),GRF_check_N=err,neck_Fz_mean=ft[:,15,2].mean())
  print(key,count,row['gate'],err,row['root_residual_max'],row['neck_Fz_mean'])
def run():
 rr=[]
 for v in [.35,.40]:
  out=D/('index%d.csv'%round(v*100))
  if not out.exists():
   res=batch('loads',['M3'],'cycle',v,[61003],driver=Loader)
   write(out,res)
  rr+=read(out)
 out=D/'stress.csv'
 if not out.exists():
  write(out,batch('loads',['M2','M4_heavyTop'],'cycle',.40,[61003],driver=Loader))
 rr+=read(out)
 write(D/'Index.csv',rr)
 write(D/'Event_Peaks.csv',(r for x in rr for r in read(D/(x['id']+'_peak.csv'))))
 a,o=native('M3')
 write(D/'Links.csv',[dict(link=l,g=w,neutral_COM_mm=fmt(c),local_COM_mm=fmt(c-o[l]),Jc_gmm2=fmt(pack(j))) for l,(w,c,j) in a.items()])
if __name__=='__main__':run()
