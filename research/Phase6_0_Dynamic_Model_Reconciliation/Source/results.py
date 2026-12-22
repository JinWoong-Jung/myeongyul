"""Aggregate matched runs once. No dropped failures or bootstrap copies. Active-window vs completion statistics are distinct."""
from geometry import *
from collections import defaultdict,Counter
def f(r,k):return float(r.get(k) or 'nan')
def avg(a):
 a=[x for x in a if np.isfinite(x)]
 return float(np.mean(a)) if a else ''
def qualified(r):
 if int(r['passed']):return 'pass'
 if not int(r['complete']):return r['reason']
 tags=[]
 if not int(r['geom']):tags.append('geometry')
 if f(r,'lat_max')>.1:tags.append('lateral')
 if f(r,'tilt_max')>20 or f(r,'tilt_deg')>12:tags.append('tilt')
 if not f(r,'whole_p95')<=1.8:tags.append('impact')
 if r['scenario']=='cycle':
  if any(f(r,'stop'+str(i))>.03 for i in range(3)):tags.append('stop')
  for i in range(4):
   for k,s,t,out in [('v',f(r,'requested'),.02,'speed'),('dir',0,5,'heading'),('sat',0,20,'saturation')]:
    if abs(f(r,k+str(i))-s)>t:tags.append(out+str(i))
 else:
  if not int(r['safety']) and 'impact' not in tags and 'geometry' not in tags:tags.append('landing')
  if not int(r['reserve']):tags.append('saturation')
  if abs(f(r,'course'))>5:tags.append('heading')
  if abs(f(r,'actual')-f(r,'requested'))>.02:tags.append('speed')
 return '|'.join(tags) or 'other'
def group(rr,keys):
 z=defaultdict(list)
 for r in rr:z[tuple(r[k] for k in keys)].append(r)
 return z
def summary(z):
 assert z
 done=[r for r in z if int(r['complete'])]
 cyc=z[0]['scenario']=='cycle';n=len(z)
 out=dict(n=n,passed=sum(int(r['passed'])for r in z),complete=len(done),failed=sum(1-int(r['passed'])for r in z),early_stop=n-len(done),
   criteria_fail=len(done)-sum(int(r['passed'])for r in z),phase0_pass=sum(int(r['passed']) for r in z if r['lead']=='0'),phase1_pass=sum(int(r['passed'])for r in z if r['lead']=='1'),
   n_each=n//2,mean_speed_finish=avg(f(r,'actual')for r in done),strict_speed_pass=sum(int(r['strict_band']) for r in z if r.get('strict_band')),
   mean_x_RMSE_all_mm=avg(f(r,'rmse_mm') for r in z),mean_x_RMSE_finish_mm=avg(f(r,'rmse_mm') for r in done),
   mean_max_lateral_mm=avg(f(r,'lat_max')*1000 for r in z),worst_lateral_mm=max(f(r,'lat_max')*1000 for r in z),
   mean_abs_course_finish_deg=avg(max(abs(f(r,'dir'+str(i)))for i in range(4)) if cyc else abs(f(r,'course')) for r in done),
   mean_duration_s=avg(f(r,'duration') for r in z),failures=' / '.join(str(k)+' x'+str(c)for k,c in Counter(r['failure']for r in z if r['failure']!='pass').items()))
 if cyc:
  out.update(restarts_ok=sum(int(f(r,'n_restart_ok'))for r in z),restarts_observed=sum(int(f(r,'n_restart_windows'))for r in z),restarts_planned=n*3,
    stop_windows_ok=sum(int(f(r,'n_stop_ok'))for r in z),restarts_all_rate=sum(int(f(r,'n_restart_ok'))for r in z)/(3*n))
 for key in ['inward95','flex','head_z_std_mm','head_z_ptp_mm','head_x_rel_std_mm','torso_pitch_deg','torso_roll_deg','pelvis_pitch_deg','pelvis_roll_deg','pelvis_yaw_deg',
  'max_sat','tilt_deg','peak_torque_Nm','peak_speed_rad_s','slip_peak_ms','peak_one_Fz_N','peak_sum_Fz_N','whole_p95','impact','P13_active_W','support_acc_pct','yaw_err_deg','roll_err_deg','pitch_err_deg','forward_rmse_mm','guard_pct','gap_mm']:
  out['mean_'+key]=avg(f(r,key) for r in z)
 for k in ['peak_torque_Nm','peak_speed_rad_s','peak_sum_Fz_N','max_sat','tilt_max']:
  out['worst_'+k]=max(f(r,k)for r in z)
 return out
def run():
 rr=[];index={r['tag']:r for r in read(root/'Model_Version_Register.csv')}
 files=sorted((root/'Logs').glob('*.csv'))+[root/'Load_Handoff/Index.csv']
 for file in files:
  for r in read(file):
   sec=r['section'];tag=r['model'];role='supplement'
   if sec.startswith('reference'):role='replication'
   if sec in ('main0','main1','extended'):role='main'
   if sec in ('wiring','D40','D40s','D35s') and tag in ('M5_pair','M5_access'):role='main'
   if sec.startswith('oracle'):role='oracle'
   if sec.startswith('screen'):role='screen'
   if sec.startswith('stress_'):role='stress'
   if sec in ('pilot','loads','fixed'):role=sec
   r.update(cohort=role,trace='Logs/traces/'+r['id']+'.npz',source=str(file.relative_to(root)).replace('\\','/'),failure=qualified(r),
     fk_parameters=r.get('fk_parameters',tag),xml_sha256=index[tag]['xml_sha256'],actor_input=52,actor_output=13)
   rr.append(r)
 assert len(set(r['id'] for r in rr))==len(rr)
 assert all((root/r['trace']).is_file()for r in rr)
 assert all((r['method']=='A_x')==(r['truth_input']!='none') for r in rr)
 assert all(r['failure']!='other' for r in rr if r['cohort']in ('main','screen','stress','oracle'))
 r0=['id','cohort','model','method','scenario','requested','seed','lead','passed','complete','failure','duration','actual','rmse_mm','lat_max','trace','source']
 write('Experiment_Register.csv',({**{k:r.get(k,'')for k in r0},**r}for r in rr))
 print('registry',len(rr),Counter(r['cohort']for r in rr))
 main=[r for r in rr if r['cohort']=='main']
 assert len(group(main,['model','scenario','requested','seed','lead']))==len(main)
 for key,file in [('main','Walking_Comparison.csv'),('oracle','Checks/Oracle_Comparison.csv'),('stress','Checks/Stress.csv'),('fixed','Checks/Fixed_FK.csv'),('replication','Checks/Regression_Groups.csv')]:
  z=[r for r in rr if r['cohort']==key]
  fields=['model','method','stress','scenario','requested']
  out=[dict(**dict(zip(fields,ids)),**summary(t)) for ids,t in group(z,fields).items()]
  write(file,out)
  if key=='main':
   for x in out:
    if x['model']=='M3':
     print(x['requested'],x['scenario'],x['passed'],x['complete'],x['phase0_pass'],x['phase1_pass'],round(x['mean_speed_finish'],5),round(x['mean_x_RMSE_all_mm'],3),round(x['worst_lateral_mm'],2),x['failures'])
 fields=['model','scenario','requested','lead']
 splits=[]
 for ids,t in group(main,fields).items():
  rec={**dict(zip(fields,ids)),**summary(t)}
  for k in ['n_each','phase0_pass','phase1_pass']:rec.pop(k)
  splits.append(rec)
 write('Checks/By_Lead.csv',splits)
 a={r['original']:r for r in read(root/'Checks/Phase6A_Reproduction.csv')}
 ref={(r['scene'],r['target'],r['seed'],r['lead']):r for r in a.values()}
 paired=[]
 for r in main:
  if r['model']!='N2_W':continue
  prev=ref[r['scenario'],r['requested'],r['seed'],r['lead']]
  paired.append(dict(id=r['id'],original=prev['id'],same_pass=r['passed']==prev['passed'],delta_rmse=f(r,'rmse_mm')-f(prev,'rmse_mm'),delta_duration=f(r,'duration')-f(prev,'duration')))
 write('Checks/Batch_Parity.csv',paired)
 print('parity',len(paired),sum(not r['same_pass'] for r in paired),max(abs(r['delta_rmse'])for r in paired))
 # Paired sensitivity. Use co-batched baseline. Avoid counting duplicate seeds from later diagnostic reruns.
 dd=group(rr,['section','model','requested','scenario'])
 pairs=[];seen=set();sens=[]
 for row in rr:
  t=row['model'];sec=row['section'];s=row['requested']
  if not (t.startswith('S_') or t.startswith('M5_')) or row['cohort']=='fixed':continue
  key=(t,s,row['seed'],row['lead'])
  if key in seen or row['scenario']!='cycle':continue
  base='N2_W' if t.startswith('S_swap') else 'M3'
  control=dd['main0' if sec=='main1' else sec,base,s,'cycle']
  match=next((r for r in control if r['lead']==row['lead'] and r['seed']==row['seed']),None)
  if match is None:continue
  seen.add(key);pairs.append((row,match))
 for (t,s),zs in group([dict(r=r,b=b,tag=r['model'],v=r['requested'])for r,b in pairs],['tag','v']).items():
  cases=[z['r']for z in zs];ctrl=[z['b']for z in zs]
  base=ctrl[0]['model'];rec=index[t];z0=summary(ctrl);z1=summary(cases)
  sens.append(dict(tag=t,base=base,requested=s,category=rec['role'],change=rec['change'],delta_g=f(rec,'g')-f(index[base],'g'),
    control_pass=z0['passed'],lost_pairs=sum(a['passed']=='0' and b['passed']=='1' for a,b in zip(cases,ctrl)),
    gained_pairs=sum(a['passed']=='1' and b['passed']=='0'for a,b in zip(cases,ctrl)),
    delta_mean_lateral_mm=z1['mean_max_lateral_mm']-z0['mean_max_lateral_mm'],delta_mean_sat_pp=z1['mean_max_sat']-z0['mean_max_sat'],
    delta_mean_rmse_mm=z1['mean_x_RMSE_all_mm']-z0['mean_x_RMSE_all_mm'],**z1))
 write('Mass_Sensitivity.csv',sens)
 write('Checks/Sensitivity_Pairs.csv',(dict(case=r['id'],control=b['id'],passed=r['passed'],control_pass=b['passed'],delta_max_x_mm=1000*(f(r,'lat_max')-f(b,'lat_max'))) for r,b in pairs))
 write('Checks/Errors.csv',(dict(id=r['id'],reason=r['failure'],complete=r['complete'],stop_s=r['duration'],lateral_mm=1000*f(r,'lat_max'),sat=f(r,'max_sat'),tilt=f(r,'tilt_max')) for r in main if r['passed']=='0'))
 print('S',len(sens),len(pairs))
if __name__=='__main__':run()
