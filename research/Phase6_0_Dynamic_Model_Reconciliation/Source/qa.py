"""Release QA. Check actual files and invariants, never remap non-study runs as our own."""
import os,sys,hashlib,re,ast
from geometry import *
from common import model,mj,sha,M,C,F,R
from results import f
from pathlib import Path
def check():
 checks=[]
 def test(n,b,obs):
  checks.append(dict(test=n,passed=int(b),observed=obs))
  if not b:print('FAILED',n,obs,flush=True)
 def high(z,k):return max(abs(float(i[k]))for i in z)
 def source(p):return hashlib.sha256(p.read_bytes()).hexdigest()
 ts=read('Experiment_Register.csv')
 test('unique runs',len(set(r['id']for r in ts))==len(ts)==1994,len(ts))
 ms=read('Model_Version_Register.csv');models=[]
 b=model('N2_W')
 for v in ms:
  tag=v['tag'];m=model(tag);props=[]
  hashes=sha(M/(tag+'.xml'))
  s=json.loads((F/(tag+'.json')).read_text())
  eq=all(np.array_equal(getattr(m,k),getattr(b,k))for k in ['jnt_pos','jnt_axis','jnt_range','jnt_bodyid','body_pos','body_quat','body_parentid','dof_armature','dof_damping','actuator_trnid','geom_pos','geom_size','geom_type','geom_contype','geom_conaffinity','sensor_objid','site_pos','site_quat','qpos0'])
  g=abs(float(v['g'])-m.body_mass.sum()*1000);marg=2*np.max(m.body_inertia[1:],axis=1)-m.body_inertia[1:].sum(1)
  models.append(dict(model=tag,static_equal=eq,dm_g=g,min_I=m.body_inertia[1:].min(),min_triangle=-marg.max(),hash_ok=hashes==s['xml_sha256']==v['xml_sha256']))
 write('Checks/XML_Validation.csv',models)
 test('XML topology, hashes, mass and inertia',all(x['static_equal']and x['dm_g']<1e-6 and x['min_I']>0 and x['min_triangle']>0 and x['hash_ok']for x in models),len(models))
 sd=[v for v in ms if v['scope']=='family']
 test('family and origin copies',len(sd)==10 and all(sha(M/(tag+'.xml'))==sha(R.parent/'Phase6A_State_Estimation/Models'/(tag+'.xml'))for tag in ['N2_X','N2_W']),len(sd))
 test('frozen actor and normalization',high(read(C/'Actor_Tensors.csv'),'max_abs')==0 and len(read(C/'Actor_Tensors.csv'))==11,11)
 test('drive text',sum(x['Drive_vs_local_6A_clean_text']=='True'for x in read(C/'Drive_Readback.csv'))==3,3)
 assert all(sha(R.parent/x['file'])==x['sha256'] for x in read(C/'Input_SHA256.csv'))
 test('stored inputs unchanged',True,len(read(C/'Input_SHA256.csv')))
 raw=next(D.glob('*.iam'));buf=raw.read_bytes()
 refs=sorted(set(re.findall(r'[A-Za-z0-9_-]{2,}\.iam',buf.decode('utf-16-le',errors='ignore'),re.I))-{raw.name})
 test('native root signature + subassembly string count',buf[:8].hex()=='d0cf11e0a1b11ae1' and len(refs)==17 and len(buf)==json.loads((R/'References/Native_Assembly_Index.json').read_text())['bytes'],len(refs))
 write('Checks/Native_Parent.csv',(dict(sha256=sha(raw),member_text=k,access='UTF16 name only') for k in refs))
 pc=read('Part_To_Link_Mapping.csv')
 test('part count and sum',len(pc)==624 and abs(sum(float(r['nominal_g']) for r in pc)-float(ms[3]['g']))<1e-5,len(pc))
 mxyz=read(C/'Moment_Closure.csv')
 test('link to whole reconstruction',high(mxyz,'parts_dJ_gmm2')<.001 and high(mxyz,'parts_dc_mm')<.00001,high(mxyz,'parts_dJ_gmm2'))
 test('independent FK',len(read(C/'FK_Independent.csv'))==142 and high(read(C/'FK_Independent.csv'),'part_centroid_err_mm')<.001,142)
 test('48 archived actuations',len(json.loads((D/'verify_5A8_20261215_220736.json').read_text())['drive']['rows'])==48,48)
 test('joint audit',sum(x['match']=='True' for x in read('Joint_Kinematics_Audit.csv'))==15,15)
 test('motor inventory',len(read(C/'Servo_Audit.csv'))==15 and high(read(C/'Servo_Audit.csv'),'delta_g')<.003,15)
 test('cable partitions',abs(sum(f(x,'nominal_g')for x in pc if x['category']=='cables')-254.683)<.001,254.683)
 test('print grid',len(read(C/'Print_0.2.csv'))==225 and high(read(C/'Print_0.2.csv'),'bad_rays')==0,225)
 test('collision scan',len(read(C/'O19_Walking.csv'))==24 and high(read(C/'O19_Walking.csv'),'n_hull_hit')==0,24)
 iso=[i for file in C.glob('Isolation_*.csv')for i in read(file)]
 test('isolation',len(iso)==480 and high(iso,'max_abs')==0,len(iso))
 test('sensor-only main',all(r['truth_input']=='none' and r['method']=='F3'and [f(r,k)for k in ['command_ms','joint_ms','imu_ms']]==[4.,4.,2.] for r in ts if r['cohort']=='main'),sum(x['cohort']=='main' for x in ts))
 x=read(C/'Phase6A_Reproduction.csv')
 test('replication',len(x)==76 and high(x,'max_abs')==0 and all(i['passed']==i['archived_pass']for i in x),len(x))
 y=read(C/'Batch_Parity.csv');test('pass parity',all(k['same_pass']=='True'for k in y),len(y))
 a=read('Walking_Comparison.csv')
 test('600 primary runs no pilot/load/repeat',sum(int(x['n'])for x in a)==600 and all(int(x['n'])==int(x['passed'])+int(x['failed'])for x in a),len(a))
 n=0
 for x in a:
  if x['model']=='M3':
   assert int(x['passed'])=={'std':[6,15,12],'cycle':[6,16,9]}[x['scenario']][['0.2','0.35','0.4'].index(x['requested'])];n+=1
 test('M3 independent counts',n==6,n)
 diagnostic=[]
 for fold,table in [('Replay','Width'),('Single','Pairs')]:
  extra=read(C/fold/'Diagnostic_Register.csv');meta={x['id']:x for x in read(C/fold/(table+'.csv'))}
  for r in extra:
   desc=meta[r['id']]
   assert sha(R/r['trace'])==desc['sha256'] and r['truth_input']=='none'
   with np.load(R/r['trace']) as z:
    assert z['pose'].shape==(round(f(r,'duration')*50),22) and all(np.isfinite(z[key]).all() for key in z.files)
    if fold=='Replay':
     other='loads' if desc['actor_batch']=='2' else 'main0'
     with np.load(R/'Logs/traces'/(other+'_'+r['id'].split('_',1)[1]+'.npz')) as archive:
      assert len(z.files)==len(archive.files)==18 and all(np.array_equal(z[k],archive[k]) for k in z.files)
   diagnostic.append(r['id'])
  if fold=='Single':
   ref={x['id']:x for x in ts}
   assert all(int(ref[z['ref']]['passed'])==int(z['main_pass']) for z in meta.values())
   for x in read(C/'Single/Comparison.csv'):
    trial=[r for r in extra if r['scenario']==x['scenario'] and r['requested']==x['requested']]
    assert len(trial)==16 and sum(int(i['passed']) for i in trial)==int(x['passed'])
 test('batch width controls reproduce exact traces and independent single inference',len(set(diagnostic))==68 and not set(diagnostic).intersection({x['id']for x in ts}),len(diagnostic))
 test('paired sensitivity',len(read(C/'Sensitivity_Pairs.csv'))==sum(int(z['n']) for z in read('Mass_Sensitivity.csv'))==580,580)
 q=read(C/'First_Support_and_Peaks.csv');test('true lateral peak',high(q,'max_discrepancy_mm')<.0001,len(q))
 loaded=read('Load_Handoff/Index.csv')
 load_rows=[]
 for x in loaded:
  path=R/'Load_Handoff'/(x['id']+'.npz');data=np.load(path)
  with np.load(R/x['trace']) as z:
   diff=np.max(abs(data['qpos'][9::10]-z['pose']))
  assert np.all(np.isfinite(data['ddq_rad_s2'])) and data['axis13'].shape[1:]==(13,3)
  assert data['F_N'].shape[1:]==(16,3) and data['tau_Nm'].shape[1]==15 and diff==0
  assert all(path.with_name(path.stem+'_'+k+'.csv').exists() for k in ['axes','wrench','contacts','feet','mounts','peak'])
  load_rows.append(dict(file=path.name,hash=sha(path),samples=len(data['qpos']),max_qpos_diff=diff,peak_unit_axis_error=np.max(abs(np.linalg.norm(data['axis13'],axis=2)-1))))
 write('Checks/Load_Archive.csv',load_rows)
 test('load archives',len(loaded)==8 and high(load_rows,'peak_unit_axis_error')<1e-5,sum(z['samples']for z in load_rows))
 v=read('Load_Handoff/Validation.csv')
 test('contact and head impulse checks',high(v,'foot_vertical_difference_N')<1e-4 and high(v,'head_impulse_error_Ns')<.02,high(v,'head_impulse_error_Ns'))
 ext=R.parent/'Phase6D_Structural_Reliability'
 if (ext/'Checks/direct.csv').exists():
  z=read(ext/'Checks/direct.csv')
  test('6D load hash readback',len(z)==8 and all(any(r['file']==x['id']+'.npz' and r['hash']==x['sha256'] for r in load_rows) for x in z),len(z))
  a=[r for r in read(ext/'Calculations/M3D.csv')if r['plant']=='M3']
  test('6D unmodified M3 paired replay',len(a)==4 and high(a,'delta_qpos')==0,len(a))
 test('video files decoded',all(sha(R/'Walking_Videos'/r['file'])==r['sha256'] and r['decoded']=='yes' for r in read(C/'Videos.csv')),len(read(C/'Videos.csv')))
 test('no zip created',not list(R.glob('**/*.zip')),0)
 # Concurrent 6D jobs can leave extra traces in the shared path. Keep them under their own IDs.
 actual=set(p.stem for p in (R/'Logs/traces').glob('*.npz'));ids=set(r['id']for r in ts)
 foreign=sorted(actual-ids)
 if foreign:write('Checks/External_Traces.csv',[dict(id=k,sha=sha(R/'Logs/traces'/(k+'.npz')),ownership='6D other study / excluded')for k in foreign])
 test('trace coverage',ids.issubset(actual)and all(k.startswith('6D_') for k in foreign),str(len(ids))+' + separate '+str(len(foreign)))
 if '--all' in sys.argv:
  n=0
  for x in ts:
   with np.load(R/x['trace']) as z:
    assert z['pose'].shape==(round(f(x,'duration')*50),22) and np.isfinite(z['pose']).all() and np.isfinite(z['com']).all() and np.isfinite(z['est']).all(),x['id']
    n+=len(z['pose'])
  test('all trace duration and finite pose, COM and estimate',True,n)
 for p in (R/'Source').glob('**/*.py'):ast.parse(p.read_text(encoding='utf-8-sig'))
 test('Python parse',True,len(list((R/'Source').glob('**/*.py'))))
 if '--release' in sys.argv:
  required=['README.md','PROGRESS.md','Design_Decision_Brief.md','Dynamic_Model_Report.md','Open_Issues.md','Phase6B_Handoff.md','Load_Handoff/README.md','Phase5B1_Handoff.md']
  regen=read(C/'Regeneration.csv')
  test('standalone model regeneration from preserved grids',len(regen)==63 and all(z['regenerated']==z['archived']==sha(M/z['file']) for z in regen),len(regen))
  assert len(list((R/'Graphs').glob('*.png')))==6
  test('figure and video sources',all((R/'Logs/traces'/(x[k]+'.npz')).is_file() for k in ('left','right') for x in read(C/'Videos.csv')),6)
  links=0
  for s in required:
   file=R/s
   for k in re.findall(r'\]\(([^)]+)\)',file.read_text(encoding='utf-8-sig')):
    if k.startswith(('https://','http://','#')):continue
    assert (file.parent/k.split('#')[0]).exists(),(file,k)
    links+=1
  test('release files and document links',True,links)
 write('Checks/QA.csv',checks)
 print('QA',len(checks),sum(x['passed'] for x in checks))
 assert all(v['passed']for v in checks)
if __name__=='__main__':check()
