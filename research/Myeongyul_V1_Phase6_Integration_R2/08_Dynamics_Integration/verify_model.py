"""Read-only. Run in 08_Dynamics_Integration with Python 3.12, MuJoCo 3.14.0 and NumPy. No policy inference or actuation."""
from pathlib import Path
import csv,json,hashlib
import numpy as np
import mujoco as mj
home=Path(__file__).resolve().parent.parent
root=home/'06_Research_Index/Evidence'
p=root/'M3'
def rr(x):return list(csv.DictReader(x.open(encoding='utf-8-sig')))
def H(x):return hashlib.sha256(x.read_bytes()).hexdigest()
def xyz(s):return np.fromstring(s,sep=' ')
def unpack(x):return xyz(x)[[[0,3,4],[3,1,5],[4,5,2]]]
def parallel(c):return (c@c)*np.eye(3)-np.outer(c,c)
model=mj.MjModel.from_xml_path(str(p/'Models/M3.xml'))
xml=H(p/'Models/M3.xml')
assert xml==next(t['sha256'] for t in rr(p/'Checks/Version_Scope.csv') if t['version']=='M3')
assert H(p/'Inputs/pathB_5000k_actor.pt')==json.loads((p/'Checks/Actor_Contract.json').read_text('utf-8-sig'))['compiled_actor']
joints=rr(root/'A9/Joint_Motor_Map_5A9.csv')
assert len(joints)==model.njnt-1==15
m=rr(p/'Part_To_Link_Mapping.csv');assert len(m)==624
m=[q for q in m if float(q['nominal_g'])>0];assert len(m)==477
def calc(m):
 M=sum(float(q['nominal_g']) for q in m)
 c=sum(float(q['nominal_g'])*xyz(q['neutral_COM_mm']) for q in m)/M
 J=sum(unpack(q['Jc_gmm2'])+float(q['nominal_g'])*parallel(xyz(q['neutral_COM_mm'])-c) for q in m)
 return M,c,J
tab=lambda key:{q['link']:q for q in rr(p/(key+'_Reconciliation.csv')) if q['model']=='M3'}
mass,com,inertia=map(tab,['Mass','COM','Inertia']);assert len(mass)==18
errs=[]
for k in mass:
 M,c,J=calc(m if k=='TOTAL' else [q for q in m if q['link']==k])
 delta=[abs(M-float(mass[k]['g'])),float(np.max(abs(c-xyz(com[k]['world_mm'])))),float(np.max(abs(J-unpack(inertia[k]['Jc_gmm2']))))]
 assert min(np.linalg.eigvalsh(J))>0
 errs.append(delta)
print('max residual g mm gmm2',np.max(errs,axis=0))
assert (np.max(errs,axis=0)<[1e-5,1e-5,0.02]).all()
M,c,J=calc(m);assert abs(model.body_mass.sum()*1000-M)<1e-5
dat=mj.MjData(model);mj.mj_forward(model,dat);assert np.isfinite(dat.qacc).all()
print('MuJoCo',mj.__version__,'XML',xml,'axes',model.njnt-1,'body_sum_g',model.body_mass.sum()*1000,'COM_mm',c)
records=rr(p/'Experiment_Register.csv')
main=[x for x in records if x['cohort']=='main']
assert len(set(x['id'] for x in main))==len(main)==600
for t in rr(p/'Walking_Comparison.csv'):
 if t['model']!='M3':continue
 sub=[x for x in main if x['model']=='M3' and x['method']=='F3' and x['requested']==t['requested'] and x['scenario']==t['scenario']]
 assert len(sub)==len(set((x['seed'],x['lead']) for x in sub))==int(t['n'])
 assert sum(int(x['passed']) for x in sub)==int(t['passed'])
 print(t['scenario'],t['requested'],t['passed'],'/',len(sub))
 if t['scenario']=='cycle' and t['requested']=='0.4':
  assert sum(int(x['complete']) for x in sub)==16
  bad=[x['failure'] for x in sub if int(x['passed'])==0];assert bad==['lateral']*7
  peaks={t['id']:t for t in rr(p/'Checks/First_Support_and_Peaks.csv')}
  assert all((abs(float(peaks[x['id']]['peak_x_mm']))>100)==(x['failure']=='lateral') for x in sub)
for name,n in [('Phase6A_Reproduction',76),('Actor_Tensors',11)]:
 checks=rr(p/('Checks/'+name+'.csv'));assert len(checks)==n and not any(float(x['max_abs']) for x in checks)
assert len(rr(p/'Checks/FK_Independent.csv'))==142
print('archived records 76 W / 11 tensor / 142 FK checked')
load=next((p/'Load_Handoff').glob('*.npz'));assert H(load)==next(x['sha256'] for x in rr(root/'D6/Checks/direct.csv') if x['id']==load.stem)
with np.load(load,allow_pickle=False) as z:
 assert len(z['tau_Nm'])==18000
 print('500 Hz sample',load.stem,len(z['tau_Nm']),'fields',z.files)
for t in rr(p/'Checks/Videos.csv'):
 assert H(p/'Walking_Videos'/t['file'])==t['sha256']
 for side in ['left','right']:
  x=next(y for y in main if y['id']==t[side])
  assert (p/x['trace']).is_file()
print('PASS | archive and forward model only')
