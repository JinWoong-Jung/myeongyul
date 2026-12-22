"""Reconcile 5A9 at part level. Entries carry their own centroidal inertia, never both a parent tensor and its constituents."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
from geometry import *
from collections import defaultdict
X={r['part']:r for r in read(root/'References/Updated_Mass_and_BOM.csv') if r['variant']=='X'}
def make():
 a=Assembly()
 pr={(r['part'],r['mode']):r for r in read(root/'Checks/Print_0.2.csv')}
 correction={x['id'][6:]:x for x in a.items if x['id'].startswith('excor_')}
 data=[];check=[];fabrics=[]
 def add(name,l,category,mat,kind,notes,props,src='',motor='',g0=None):
  w,c,J=props[1]
  assert all(m>=0 and valid(j) for m,p,j in props),(name,props)
  data.append(dict(part=name,link=l,category=category,material=mat,basis=kind,source=src,motor=motor,
    raw_g=g0 if g0 is not None else w,min_g=props[0][0],nominal_g=w,max_g=props[2][0],neutral_COM_mm=fmt(c),
    Jc_gmm2=fmt(pack(J)),note=notes,props=props))
 for r in a.parts:
  n,l,b,m,cat=r['part'],r['link'],r['basis'],float(r['mass_g']),r['category']
  c=xyz(r)
  if not m:
   add(n,l,cat,'REF','미산입','참조 형상만 사용 또는 제외',[(0,c,np.zeros((3,3)))]*3,r['file']);continue
  t=a.mesh(l,n);v,cm,j=moments(t)
  check.append(dict(part=n,link=l,mesh_volume_ratio=v/float(r['volume_mm3']),mesh_center_delta_mm=np.linalg.norm(cm-c),positive=valid(j)))
  assert valid(j)
  props=[(m,c,m*j)]*3;kind='CAD 체적';notes='중립 체적, CAD 질량·중심, 메시 단위관성'
  if n in correction:
   ref=X[n[3:]];w=float(ref['g']);b=ref['material_or_method']
   props=[(w,c,w*j)]*3;kind='연구 추정';notes='E-X 재질 대체, 자체 관성도 변경'
  elif b=='PETG':
   props=[]
   for mode in ('light','nom','dense'):
    s=pr[n,mode];w=float(s['g'])
    props.append((w,c+vec(s['delta_c_mm']),w*(j+unpack(vec(s['delta_J_per_g'])))))
   notes='0.2 mm 복셀·고체 대비 1차/2차 모멘트 보정';kind='CAD 체적+가정'
  if cat=='servo':kind='제조사 공칭값(5A9 인용)';notes='부품별 분배는 CAD 체적비'
  add(n,l,cat,b,kind,notes,props,r['file'],r['servo_instance'],m)
 patterns={'battery_PT_4S_2200':'N2_Battery_REF','elec_Pi5_active_cooler':'N2_Pi5_REF_[0-9]+',
 'elec_U2D2':'N2_U2D2_REF_[0-9]+','elec_EStop_button_body':'N2_EStop_(Body|Button)_REF','elec_PCB_R':'N2_PCB_R_REF_[0-9]+',
 'elec_modules_main_switch':'N2_(Side_Module_[LR]_REF_[0-9]|Module_Rear_REF|Module_Top_[LR]_REF)',
 'elec_HP60C_camera':'EX_R_HP60C','elec_SPK_speaker':'EX_R_SPK','elec_XVF3800_mic':'EX_R_XVF3800'}
 for r in a.items:
  n,l,cat=r['id'],r['link'],r['category']
  if n.startswith(('build_','excor_')):continue
  c=xyz(r);weights=[float(r[k+'_g']) for k in ['low','nominal','high']];w=weights[1]
  k='가정' if r['grade']=='C' else '연구 추정'
  mat=cat;method='';geom=None;surf=False;J=np.zeros((3,3))
  if n in patterns:
   geom=a.match(patterns[n]);mat='mixed electronics' if cat!='battery' else 'PT 4S 2200'
   if cat=='battery':k='공칭값(판매처 인용)'
  elif n.startswith(('costume_','fabric_','foam_')):
   stem=r['geometry'].split()[0];geom=stl(stem);surf=cat=='fabric'
   if 'Baji' in n:
    allowed=tuple(l[:2]+name for name in ('hip_roll','thigh','shank','ankle'))
    geom=geom[a.nearest(geom,allowed)==l]
   if not surf:mat=stem.split('_')[1]
   else:
    area=moments(geom,True)[0]*1e-6
    fabrics.append(dict(part=n,link=l,mesh_m2=area,effective_g_m2=w/area,flat_equiv_g_m2_if_10pct_seam=w/(1.10*area),g=w,
     separate_10pct_extra_g=w*.10,method='5A9 단위면적당 봉제완성 환산. 재단 전 원단값 미확정'))
  elif n.startswith('cable_'):
   mat='wire+connector'
   if 'gpio' not in n:
    key=n[6:11] if not 'X6' in n else 'X6';geom=a.mesh('Cables_5A6_C','CBL_'+key)
    geom=geom[a.nearest(geom)==l];surf=True
   else:
    P=np.array(json.loads(next(x for x in read(root/'References/wiring_new.csv') if x['route']=='gpio')['points']))
    sel=a.nearest(P[:,None,:])==l;P=P[sel]
    if len(P)>1:
     d=np.diff(P,axis=0);p=(P[:-1]+P[1:])/2
     _,cm,jj=combine([(h,b,h*shift(u)/12) for h,b,u in zip(np.linalg.norm(d,axis=1),p,d)])
     J=jj/_;method='polyline'
  elif '_head_' in n:
   ref=next(x for key,x in X.items() if re.sub(r'\W+','_',key)==n[9:])
   J=unpack([float(ref['I'+h])*1e9/w for h in ('xx','yy','zz','xy','xz','yz')]);method='X item tensor'
  if geom is not None:
   assert len(geom)>0,n
   vol,cm,J=moments(geom,surf)
   if (not valid(J) or np.linalg.norm(cm-c)>1) and not surf:
    vol,cm,J=moments(geom,True);surf=True
   method=('area' if surf else 'solid')+' |dCOM|=%.3f mm'%np.linalg.norm(cm-c)
   check.append(dict(part=n,link=l,mesh_center_delta_mm=np.linalg.norm(cm-c),positive=valid(J)))
  if not method:method='point'
  add(n,l,cat,mat,k,method+' / '+r['basis'],[(g,c,g*J) for g in weights],r['geometry'])
 # Neutral cable groups are a rigid approximation. Restrict nearest-body assignments to plausible anchors.
 changes=[]
 for x in data:
  n=x['part'];l=x['link'];x['original_link']=l
  if x['category']!='cables':continue
  if n.startswith('cable_UP') or n.startswith('cable_X6'):new='torso'
  elif n.startswith('cable_LO'):
   i=int(n[9:11]);s='l_' if i<=7 else 'r_';k=(i-1)%7
   allowed=[['torso','pelvis'],['pelvis',s+'hip_yaw',s+'hip_roll'],[s+'hip_roll'],[s+'hip_roll',s+'thigh'],[s+'thigh'],[s+'thigh',s+'shank',s+'ankle'],[s+'ankle']][k]
   if i==15:allowed=['torso','pelvis']
   new=l if l in allowed else a.nearest(x['props'][1][1].reshape(1,1,3),tuple(allowed))[0]
  else:new=l
  if new!=l:
   x['link']=str(new);changes.append(dict(part=n,old=l,new=new,g=x['nominal_g'],reason='restricted cable anchors, harness proxy'))
 write('Checks/Cable_Assignment.csv',changes)
 write('Checks/Mesh_Moments.csv',check)
 write('Checks/Textiles.csv',fabrics)
 return data
def summarize(data,links,mode='nom'):
 def select(x):
  if mode=='legLight':return 0 if x['link'][:2] in ('l_','r_') and x['material']=='PETG' else 1
  if mode=='heavyTop':return 2 if x['category'] in ('electronics','head_foam','fabric') and x['link'] in ('head','torso') else 1
  return {'light':0,'nom':1,'dense':2}[mode]
 return {l:combine(x['props'][select(x)] for x in data if x['link']==l) for l in links}
def harness(data):
 # Phase6C A and D have a different baseline than 5A9. Bridge removed 4th leg segment explicitly.
 net={(r['layout'],r['segment']):r for r in read(root/'References/Network6C.csv')}
 ops=[]
 def entry(k,link,g,c,how,j=None):
  ops.append(dict(operation=k,link=link,g=g,neutral_mm=fmt(c),Jc_gmm2=fmt(pack(np.zeros((3,3)) if j is None else j)),basis=how))
 for s,side,nums in [(1,'L',[1,2,3,4,5]),(-1,'R',[8,9,10,11,12])]:
  rem=net['A',side+'4'];new=net['D','knee_'+side]
  route=[[x for x in data if x['part'].startswith('cable_LO_%02d_'%n)] for n in nums]
  def g(row):return float(row['mm'])*float(row['g_m'])/1000
  old=sum(x['nominal_g'] for x in route[-1])
  for x in route[-1]:
   m,c,j=x['props'][1]
   for k,d in [('bridge',g(rem)+float(rem['fixed_g'])-old),('remove_wire',-g(rem)),('remove_plugs',-float(rem['fixed_g']))]:
    entry(k+side,x['link'],m*d/old,c,'5A9 LO_%02d -> 6C %s4 -> remove'%(nums[-1],side),j*d/old)
  lengths=[float(net['A',v]['mm']) for v in ['leg_feed_'+side]+[side+str(i) for i in range(1,5)]]
  assert sum(lengths)==float(new['mm'])
  # Allocate distributed cable along the five route groups. Constrain attachments to those links actually connected.
  for seg,group,mm in zip(nums,route,lengths):
   lo=sum(x['nominal_g'] for x in group)
   for x in group:
    m,c,j=x['props'][1];w=g(new)*mm/sum(lengths)/lo
    l=x['link']
    if l=='head':l='torso'
    entry('new_pair_'+side,l,w*m,c,'6C length, LO_%02d local split proxy'%seg,j*w)
  for l,c in [('torso',[s*35,-15,345]),(side.lower()+'_thigh',[s*41,-40,120])]:
   entry('new_plugs_'+side,l,float(new['fixed_g'])/2,c,'6C fixed split')
  for part,g0 in [('signal_tail',1.2),('adapter',3.),('holder',1.)]:
   entry(part+side,side.lower()+'_thigh',g0,[s*41,-40,120],'가정, 별도 추가 시나리오')
  entry('T_change'+side,side.lower()+'_thigh',0,[s*40,-68,150],'T 제거량 미상, 분기 존속 가능. 차감 보류')
 entry('board','torso',8.,[0,25,350],'가정, 별도 추가 시나리오')
 raw=sum(x['g'] for x in ops if x['operation'].startswith(('new','remove')))
 assert abs(raw-31.49)<1e-5,raw
 write('Checks/Harness_D_Delta.csv',ops)
 def extend(full):
  a=data.copy()
  for r in ops:
   if not full and not r['operation'].startswith(('new','remove','bridge')):continue
   a.append(dict(link=r['link'],props=[(r['g'],vec(r['neutral_mm']),unpack(vec(r['Jc_gmm2'])))]*3))
  return a
 return extend(False),extend(True)
if __name__=='__main__':
 data=make()
 links=[r['body'] for r in read(D/'inertials_nominal.csv')]
 for mode in ['light','nom','dense','legLight','heavyTop']:
  b=summarize(data,links,mode);print(mode,combine(b.values())[:2])
 h=harness(data)
 for k in h:print(combine(summarize(k,links).values())[0])
 write('Checks/Parts_neutral.csv',({k:v for k,v in x.items() if k!='props'} for x in data))
