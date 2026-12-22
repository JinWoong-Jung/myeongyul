"""Phase 6-0 matched trials. Onboard FK matched to each plant via fixed calibration files."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
from experiment import *
from geometry import write,read
from scipy.spatial.transform import Rotation
from inventor import verify_indices
class Study(Trial):
 EngineType=SensorEngine
 def engine(self,code,models,sel):
  self.floors=[];plants=[];bodies=[]
  for tag,_ in models:
   spec=load(F/(tag+'.json'))
   assert spec['actor_sha256']==sha(I/'pathB_5000k_actor.pt') and spec['xml_sha256']==sha(M/(tag+'.xml'))
   m=model(tag);verify_indices(m);plants.append(m)
   bodies.append(Body(spec))
   self.floors.extend([m.geom(k) for k in ('floor','l_sole','r_sole')])
   assert np.max(abs(bodies[-1].w-m.body_mass[1:]/m.body_mass.sum()))<1e-10
   assert np.max(abs(bodies[-1].com-m.body_ipos[1:]))<1e-10
  assert not self.opt['mass_offset_kg']
  for g in self.floors:g.friction[0]=self.opt['mu']
  self.st.body.w=np.stack([bodies[i].w for i in sel]);self.st.body.com=np.stack([bodies[i].com for i in sel])
  self.select=sel
  packs=cfg['packages'][code]
  self.imax=np.array([cfg['spec'][k][2] for k in packs]);self.stall=np.array([cfg['spec'][k][1] for k in packs])
  self.idle=np.array([{'XL':.15,'XC':.06,'M210':.08,'M350':.08}[k] for k in packs])
  return self.EngineType(code,plants,sel)
 def evaluate(self,step,alive,fail,r,phase,kg):
  super().evaluate(step,alive,fail,r,phase,kg)
  t=self.last;a=t['applied'];dv=t['dq']
  power=(np.maximum(a*dv,0)/.65+(a*self.imax/self.stall)**2*11.1/self.imax+self.idle*11.024*self.opt['voltage_scale']).sum(2)
  self.evaldata[-1].update(peak_t=np.abs(a).max(1),peak_d=np.abs(dv).max(1),pwr=power.mean(1),force=t['grf'].max(1),sumfz=t['grf'].sum(2).max(1))
 def score(self,i,row,save):
  super().score(i,row,save)
  n=round(row['duration']*50)
  t={a:b[:n,i] for a,b in self.truth.items()};q=t['pose'].astype(float)
  pelvis=Rotation.from_quat(np.roll(q[:,3:7],-1,axis=1));torso=pelvis*Rotation.from_rotvec(np.eye(3)[2]*q[:,7,None])
  head_origin=self.spec['links'][1]['origin_m'];head_offset=self.spec['links'][2]['origin_m']
  head=q[:,:3]+pelvis.apply(head_origin)+torso.apply(head_offset+self.st.body.com[i,2])
  rpy=torso.as_euler('xyz',degrees=True);pel=pelvis.as_euler('xyz',degrees=True)
  ix=slice(150,None) if n>155 else slice(None)
  hz=head[ix,2]
  row.update(peak_torque_Nm=t['peak_t'].max(),peak_speed_rad_s=t['peak_d'].max(),P13_active_W=t['pwr'].mean(),peak_one_Fz_N=t['force'].max(),peak_sum_Fz_N=t['sumfz'].max(),
      torso_pitch_deg=rms(rpy[ix,0]),torso_roll_deg=rms(rpy[ix,1]),pelvis_pitch_deg=rms(pel[ix,0]),pelvis_roll_deg=rms(pel[ix,1]),pelvis_yaw_deg=rms(pel[ix,2]),
      head_z_std_mm=hz.std()*1000,head_z_ptp_mm=np.ptp(hz)*1000,head_x_rel_std_mm=(head[ix,0]-q[ix,0]).std()*1000,
      net_forward_m=q[-1,1]*-1+q[0,1],trace='Logs/traces/'+row['id']+'.npz')
  for j,name in enumerate(names):
   row['peakNm_'+name]=t['peak_t'][:,j].max()
   row['peakRadS_'+name]=t['peak_d'][:,j].max()
  if row['passed']:row['gate']='pass'
  elif not row['complete']:row['gate']=row['reason']
  else:
   bad=[]
   if row['scenario']=='cycle':
    if not row['stop_ok']:bad.append('stop/global')
    for j in range(4):
     for k,s,v in [('v',row['requested'],.02),('dir',0,5),('sat',0,20)]:
      if abs(row[k+str(j)]-s)>v:bad.append(k+str(j))
   else:
    if not row['route']:bad.append('route')
    if not row['reserve']:bad.append('saturation')
    if abs(row['course'])>5:bad.append('course')
    if abs(row['actual']-row['requested'])>.02:bad.append('speed')
   row['gate']='|'.join(bad) or 'other'
def batch(section,tags,scene,speed,seeds,alg='F3',stress='nominal',driver=Study):
 sec=20 if scene=='std' else 36
 cases=[(t,s,l,scene) for t in tags for s in seeds for l in (0,1)]
 ctl=driver(section,stress,[alg]*len(cases),cases,sec)
 scores=sim('B',[opt['p'] if speed==.4 else params(speed)]*len(cases),cases,sec,None,True,targets=[speed]*len(cases),driver=ctl)
 for i,r in enumerate(scores):ctl.score(i,r,False)
 print(section,scene,speed,alg,seeds,' '.join(t+'='+str(sum(z['passed'] for z in scores if z['model']==t))+'/'+str(2*len(seeds)) for t in tags),flush=True)
 return scores
def schedule():
 meta=load(F/'models.json');family=[k for k,v in meta.items() if v['scope']=='family'];extra=[k for k in meta if k not in family and not k.startswith(('S_bearing','S_loom','S_shift'))]
 seeds=settings['test_seeds'];confirm=[62011,62027,62039,62057,62071]
 yield 'pilot',family[:4],'std',.35,seeds[:1]
 for v in [.35,.4,.2]:
  for scene in ['cycle','std']:
   for i in range(2):
    yield 'main'+str(i),family[i*5:i*5+5],scene,v,seeds
 for v in [.35,.4]:
  for scene in ['cycle','std']:
   yield 'extended',family[:4],scene,v,confirm
   yield 'oracle',family[:4],scene,v,seeds,'A_x'
 for j in range(0,len(extra),6):
  yield 'screen%02d'%j,['M3','N2_W']+extra[j:j+6],'cycle',.35,seeds
def work(lim):
 for j,args in enumerate(schedule()):
  if j>=lim:return
  file=L/('batch_%03d.csv'%j)
  if file.exists():continue
  s=batch(*args)
  write(file,s)
  if not j:summary(s)
if __name__=='__main__':work(int(sys.argv[1]) if len(sys.argv)>1 else 1000)
