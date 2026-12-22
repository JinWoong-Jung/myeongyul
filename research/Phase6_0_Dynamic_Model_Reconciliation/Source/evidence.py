"""Lineage checks for bundled legacy estimates, connector reassignments and local cross-checks."""
from geometry import *
from collections import Counter,defaultdict
from hashlib import sha256
import xml.etree.ElementTree as ET
def run():
 base=root.parent
 src=base/'p4work';older=next(base.glob('Myeongyul_Part4_*/Myeongyul_Part4_*/reference_V0/mass/checks_pi5.json'))
 p=next(src.rglob('checks_pi5.json'))
 info=json.loads(p.read_text(encoding='utf-8-sig'))
 mass=[r for r in info['mass_rows'] if r['name'] in ['phonebot_printed','phonebot_fasteners','phonebot_servos','yaw_thrust_bearing','hip_roll_xc430_extra_left','hip_roll_xc430_extra_right']]
 write('References/Legacy_Source_Rows.csv',mass)
 sim=next(base.glob('Myeongyul_Part6_3_1*/scripts/team'))
 links=read(next(base.glob('Part5_4_*/data/Rev1_lower_links.csv')))
 inputs=[p,older,next(src.rglob('walk_pi5.xml')),src/'PhoneBot_Collision_Revalidation/walk_rev1_collision.xml',next(base.glob('Part5_4_*/data/Rev1_lower_links.csv')),next(base.glob('Part5_4_*/**/dynamics54.py')),sim/'cad/assembly.py',sim/'cad/actuators.py',sim/'sim/links.py',sim/'sim/geometry.py',base/'Phase3A_Character_First_UpperBody/Source/mass.py',base/'Phase3C234_Integrated_System_Engineering/Source/layout.py']
 snap=[];lines=[]
 for file in inputs:
  snap.append(dict(file=str(file.relative_to(base)),sha256=sha256(file.read_bytes()).hexdigest()))
  if file.suffix=='.py':
   for i,t in enumerate(file.read_text(encoding='utf-8-sig').splitlines()):
    if any(k in t for k in ['SERVO_CABLE_MASS_G','BASE_PRINT_DENSITY','BEARING_MASS','yaw_thrust_bearing','SERVO_GROUP_MASS','walk_rev1_collision.xml','credit 3-C','credit 6.4',"k=='legs'",'materials={','bearing solids','group mass','by volume','rotating horn','H1_']):
     lines.append(dict(file=str(file.relative_to(base)),line=i+1,source=t.strip()))
 write('Checks/Legacy_Hashes.csv',snap);write('References/Legacy_Source_Lines.csv',lines)
 account=read(root/'References/account.csv');w=read(root/'References/W_Delta.csv');q=read(root/'Mass_Reconciliation.csv')
 proof=[]
 for r in links:
  l=r['link'];entry=dict(link=l,lower_54_g=float(r['mass_g']))
  for tag,file in zip(['V0','Rev1'],inputs[2:4]):
   node=ET.parse(file).find('.//body[@name="'+l+'"]/inertial')
   if node is not None:entry[tag+'_g']=1000*float(node.get('mass'))
  entry['account_lower_g']=sum(float(x['g']) for x in account if x['key']=='N2' and x['link']==l and x['category']=='lower')
  entry['cloth_g']=sum(float(x['g']) for x in account if x['key']=='N2' and x['link']==l and x['category']in ('legs','garment'))
  entry['H1_other_g']=sum(float(t['g'])for t in q if t['model']=='N2_X' and t['link']==l)-entry['cloth_g']-entry['account_lower_g']
  entry['Delta_W_g']=sum(float(t['g'])for t in w if t['body']==l)
  for x in q:
   if x['link']==l and x['model'] in ('N2_X','N2_W','M2','M3'):entry[x['model']+'_g']=float(x['g'])
  assert abs(entry['N2_W_g']-entry['N2_X_g']-entry['Delta_W_g'])<1e-5
  proof.append(entry)
 write('Checks/Lineage.csv',proof)
 print('lineage',[(r['link'],r.get('V0_g'),r.get('Rev1_g'),r['lower_54_g'])for r in proof[:7]])
 cable=next(x for x in mass if x['name']=='phonebot_servos')
 assert abs(cable['mass_g']-13*57.2-32.5)<.001
 wrows=read('References/W_Delta.csv')
 print('old V0 == checks',p.read_bytes()==older.read_bytes(),'W leg chain',sum(float(x['g']) for x in wrows if re.fullmatch('[LR][1-6]',x['item'])))
 totals=[]
 for tag,filename in [('5A9 link CSV','Mass_Inertia_Links_5A9.csv'),('5A8 link CSV','mass_ledger_full_links.csv')]:
  a=read(D/filename);print(tag,len(a),list(a[0])[:5])
 print('raw', read(D/'Mass_Inertia_Links_5A9.csv')==read(D/'mass_ledger_full_links.csv'))
 print('tensors')
 for tag in ['N2_X','M2','M3']:
  v=next(r for r in read('Inertia_Reconciliation.csv') if r['model']==tag and r['link']=='l_thigh')
  print(tag,v['Jc_gmm2'][:70])
 # Verify volume-only alternate mass on the same 5A9 parts. No attribution of historical CAD geometry.
 products=[]
 for r in read('Part_To_Link_Mapping.csv'):
  if r['material']!='PETG':continue
  n=r['part'];l=r['link']
  f=next(x for x in read(D/'mass_ledger_parts.csv') if x['link']==l and x['part']==n)
  products.append(dict(link=l,part=n,volume_mm3=f['volume_mm3'],PETG_1270_g=r['raw_g'],same_solid_991_g=float(f['volume_mm3'])*.000991,actual_profile_est_g=r['nominal_g']))
 write('Checks/Material_Counterfactual.csv',products)
 # Explicit current and future ranges for weighting mass allocation, not safe limits.
 mr=read('Mass_Reconciliation.csv');bounds=[]
 for z in mr:
  if z['model']!='M3':continue
  l=z['link'];d={x['model']:float(x['g'])for x in mr if x['link']==l}
  bounds.append(dict(link=l,nominal_g=d['M3'],light_scenario_g=d['M4_light'],dense_scenario_g=d['M4_dense'],legs_light_g=d['M4_legLight'],upper_heavy_g=d['M4_heavyTop'],pair_delta_g=d['M5_pair']-d['M3'],access_delta_g=d['M5_access']-d['M3'],meaning='모델링 범위. 합격 허용차 미확정'))
 write('Checks/Link_Budgets.csv',bounds)
if __name__=='__main__':run()
