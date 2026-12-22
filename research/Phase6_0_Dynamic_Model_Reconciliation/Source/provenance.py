"""Read-only cross-check of all inputs, JIT normalization, sealed checkpoints and routing credits."""
from geometry import *
from common import sha,load,js,C,I,M,R
import torch,platform,scipy,mujoco
from collections import Counter
def run():
 base=R.parent;a=base/'Phase6A_State_Estimation'
 cp=next(base.glob('Myeongyul_Part6_3_1*/checkpoints/pathB_5000k.pt'))
 alt=next(base.glob('Myeongyul_Part6_4_Final*/handoff/Control_RL/pathB_5000k.pt'))
 pol=torch.jit.load(str(I/'pathB_5000k_actor.pt'),map_location='cpu').eval()
 with torch.serialization.safe_globals([np._core.multiarray.scalar,np.dtype,type(np.dtype('float64')),type(np.dtype('float32')),np.ndarray,np.dtypes.Int64DType,np.dtypes.Int32DType,np.dtypes.UInt32DType,np.dtypes.BoolDType,np._core.multiarray._reconstruct]):
  p=torch.load(cp,weights_only=True,map_location='cpu')
 check=[]
 for key,v in pol.state_dict().items():
  branch,k=key.split('.',1);src=p['actor' if branch=='actor' else 'actor_norm'][k]
  delta=np.max(abs(v.detach().numpy().astype(float)-np.array(src.tolist(),float)))
  check.append(dict(name=key,shape=str(list(v.shape)),dtype=str(v.dtype),max_abs=delta))
 write('Checks/Actor_Tensors.csv',check)
 test=torch.zeros(4,52);out=pol(test);print('actor',out.size(),check[-3:]);assert list(out.shape)==[4,13] and len(check)==11
 src=[cp,alt,a/'Inputs/pathB_5000k_actor.pt',I/'pathB_5000k_actor.pt',a/'Experiment_Register.csv']
 src+=list((R/'References').glob('*.*'))+list((R/'References/Inventor').glob('*.*'))+list((R/'References/Drive').glob('*.*'))
 src+=[a/'Source'/name for name in ['state_estimator.py','experiment.py','sensor_interface.py','locomotion_controller.py','legacy/sensor_plant.cpp','legacy/simulate.py','legacy/runtime.py','legacy/sensor_plant.dll']]
 for rel in ['Inputs/plant.npz','Inputs/control.json','Inputs/H1.json','Inputs/Selected.json','Models/N2_X.xml','Models/N2_W.xml','Inputs/pathB_5000k_actor.pt']:
  assert sha(a/rel)==sha(R/rel)
  src.extend([a/rel,R/rel])
 for rel in ['Phase3C234_Integrated_System_Engineering/Source/layout.py','Phase3C234_Integrated_System_Engineering/Checks/Delta.csv','Phase3C1_N2_Head_Frame_Redesign/Source/mass.py','Phase3C_N2_Detailed_Engineering/Source/revise.py','Phase4_Integrated_Robot_Optimization/Source/integrate.py','Phase6C_Electrical_System_Verification/Configs/network.csv','Phase6C_Electrical_System_Verification/Mechanical_Change_Requests.md','Phase3A_Character_First_UpperBody/Checks/account.csv','Phase4_Integrated_Robot_Optimization/Simulation_Models/N2_H1.xml','Phase3C_N2_Detailed_Engineering/Models/N2_C.xml']:
  if (base/rel).is_file():src.append(base/rel)
 write('Checks/Input_SHA256.csv',(dict(file=str(f.relative_to(base)),sha256=sha(f),bytes=f.stat().st_size) for f in dict.fromkeys(src)))
 index=load(R/'References/Drive_Index.json')
 chk=[]
 for file in index['files']:
  f=R/'References'/file['folder']/file['filename']
  assert f.is_file()
  if file['kind']=='bytes':assert f.stat().st_size==file['bytes']
  altpath=a/file['filename']
  same=altpath.read_text(encoding='utf-8-sig').strip()==f.read_text(encoding='utf-8-sig').strip() if altpath.exists() else ''
  chk.append(dict(file=f.name,acquired=file['kind'],bytes=f.stat().st_size,Drive_vs_local_6A_clean_text=same,url=file['url']))
 write('Checks/Drive_Readback.csv',chk)
 print('drive',len(chk),[(x['file'],x['Drive_vs_local_6A_clean_text']) for x in chk if x['Drive_vs_local_6A_clean_text']!=''])
 raw=read(D/'mass_ledger_parts.csv');log=[]
 for s in sorted(set(x['servo_instance']for x in raw if x['servo_instance'])):
  items=[x for x in raw if x['servo_instance']==s]
  g=sum(float(x['mass_g'])for x in items);ref={'XL430':57.2,'XC430':65,'XM430':82,'XC330':23}[s[:5]]
  assert abs(g-ref)<.003
  log.append(dict(instance=s,servo=items[0]['basis'],rows=len(items),total_g=g,reference_g=ref,delta_g=g-ref,link_assignment=' | '.join(x['part']+' @ '+x['link']+' '+x['mass_g'] for x in items)))
 write('Checks/Servo_Audit.csv',log)
 assert len(log)==15
 assert len(set((x['part'],x['link'])for x in raw))==len(raw)
 failed=[r for r in raw if r['inertia_note']]
 if failed:write('Checks/Native_Fallback.csv',failed)
 dr=read(R/'References/W_Delta.csv');rr=[]
 for k in dict.fromkeys(r['reason']for r in dr):
  z=[r for r in dr if r['reason']==k]
  rr.append(dict(reason=k,n=len(z),g=sum(float(x['g'])for x in z),items=' '.join(dict.fromkeys(x['item']for x in z))))
 write('Checks/W_credits.csv',rr)
 print('W',[(r['reason'],round(r['g'],3)) for r in rr])
 print('fallback',len(failed),Counter(x['category']for x in failed))
 m=dict(checkpoint_sha=sha(cp),checkpoint_handoff_sha=sha(alt),compiled_actor=sha(I/'pathB_5000k_actor.pt'),archived_actor=sha(a/'Inputs/pathB_5000k_actor.pt'),jit_graph=pol.code,actor_graph=pol.actor.code,norm_graph=pol.norm.code,actor_norm_count=float(pol.state_dict()['norm.count']),new_transitions=int(p['new_transitions']),ordered_names=load(I/'control.json')['names'],
   python=platform.python_version(),numpy=np.__version__,scipy=scipy.__version__,torch=torch.__version__,mujoco=mujoco.__version__)
 js(C/'Actor_Contract.json',m);print('checkpoint',m['checkpoint_sha']==m['checkpoint_handoff_sha'],m['new_transitions'])
if __name__=='__main__':run()
