"""Independent computations from link maps, ledger, raw assembly and compiled XML."""
from build import *
from common import cfg,names,load,db
from kinematics import Body
from itertools import groupby
def jl(r):return np.array(json.loads(r),float)
def gtable():
 part=read(root/'Part_To_Link_Mapping.csv')
 links=read(D/'mass_ledger_full_links.csv')
 tags=[r['tag'] for r in read(root/'Model_Version_Register.csv') if r['scope']=='family']
 v={t:native(t)[0] for t in tags}
 links0=native('M3')[1]
 for tag,b in v.items():
  b['TOTAL']=combine(b.values())
  m=model(tag);d=mj.MjData(m);mj.mj_forward(m,d)
  # RNE mass matrix translational and base rotational block, shifted to the whole COM.
  A=np.empty((m.nv,m.nv));mj.mj_fullM(m,d,A)
  g,c,j=b['TOTAL']
  err=np.linalg.norm(A[3:6,3:6]*1e9-g*shift(c)-j)
  assert err<1e-3 and np.max(abs(A[:3,:3]*1000-g*np.eye(3)))<1e-6,(tag,err)
  print('global',tag,round(g,4),c.round(3),round(err,6))
 mass=[];com=[];inertia=[];proof=[];legacy=[];wb=[]
 old=read(root/'References/Updated_Mass_and_Inertia.csv')
 for l,(g0,c0,j0) in v['N2_X'].items():
  org=links0.get(l,np.zeros(3));g1,c1,j1=v['N2_W'][l]
  for tag,b in v.items():
   g,c,j=b[l];eig=np.linalg.eigvalsh(j)
   assert eig.min()>0 and valid(j) and np.max(abs(j-j.T))<1e-5
   mass.append(dict(link=l,model=tag,g=g,X_g=g0,W_g=g1,delta_X_g=g-g0,delta_X_pct=100*(g/g0-1),delta_W_g=g-g1,delta_W_pct=100*(g/g1-1)))
   com.append(dict(link=l,model=tag,world_mm=fmt(c),link_mm=fmt(c-org),origin_mm=fmt(org),delta_X_xyz_mm=fmt(c-c0),norm_X_mm=np.linalg.norm(c-c0),norm_W_mm=np.linalg.norm(c-c1)))
   inertia.append(dict(link=l,model=tag,Jc_kg_m2=fmt(pack(j)*1e-9),Jc_gmm2=fmt(pack(j)),principal_kg_m2=fmt(eig*1e-9),triangle_margin_gmm2=eig[0]+eig[1]-eig[2],symmetry_err=np.max(abs(j-j.T)),
    ratio_diag_X=fmt(j.diagonal()/j0.diagonal()),ratio_diag_W=fmt(j.diagonal()/j1.diagonal()),relative_frobenius_X=np.linalg.norm(j-j0)/np.linalg.norm(j0),J_origin_gmm2=fmt(pack(j+g*shift(c-org)))))
  g,c,j=v['M2'][l]
  if l=='TOTAL':
   full=json.loads((D/'mass_ledger_full.json').read_text());s=full['whole_body_nominal']
   gr=full['total_g']['nominal'];cr=s['com_mm'];jr=s['I_com_g_mm2']
  else:
   s=next(r for r in links if r['link']==l);gr=float(s['mass_nominal_g']);cr=jl(s['com_mm']);jr=jl(s['I_com_g_mm2'])
   for t in ['N2_W','N2_X']:
    row=next(r for r in old if r['model']==t and r['body']==l)
    m,p,h=v[t][l]
    vals=np.array([float(row['I'+key]) for key in ['xx','yy','zz','xy','xz','yz']])
    legacy.append(dict(model=t,link=l,dm_g=m-float(row['g']),dc_mm=np.linalg.norm(p-[float(row[q+'_mm']) for q in 'xyz']),dJ_gmm2=np.linalg.norm(h-unpack(vals)*1e9)))
  proof.append(dict(link=l,raw_dm_g=g-gr,raw_dc_mm=np.linalg.norm(c-cr),raw_dJ_gmm2=np.linalg.norm(j-unpack(jr)),raw_Jrel=np.linalg.norm(j-unpack(jr))/np.linalg.norm(j)))
  bb=combine((float(r['nominal_g']),vec(r['neutral_COM_mm']),unpack(vec(r['Jc_gmm2']))) for r in part if l=='TOTAL' or r['link']==l)
  z=v['M3'][l]
  proof[-1].update(parts_dm_g=bb[0]-z[0],parts_dc_mm=np.linalg.norm(bb[1]-z[1]),parts_dJ_gmm2=np.linalg.norm(bb[2]-z[2]))
  assert abs(bb[0]-z[0])<1e-6 and np.linalg.norm(bb[1]-z[1])<1e-6 and np.linalg.norm(bb[2]-z[2])<.001
 print('raw_check',max(r['raw_Jrel'] for r in proof),'legacy',max(r['dJ_gmm2'] for r in legacy))
 write('Mass_Reconciliation.csv',mass);write('COM_Reconciliation.csv',com);write('Inertia_Reconciliation.csv',inertia)
 write('Checks/Moment_Closure.csv',proof);write('Checks/Legacy_Closure.csv',legacy)
 for l in v['M3']:
  pp=[r for r in part if r['link']==l or l=='TOTAL']
  for cat in sorted(set(r['category'] for r in pp)):
   z=[r for r in pp if r['category']==cat]
   if sum(float(r['nominal_g']) for r in z)==0:continue
   mm,cm,jj=combine((float(r['nominal_g']),vec(r['neutral_COM_mm']),unpack(vec(r['Jc_gmm2'])))for r in z)
   J=jj+mm*shift(cm-v['M3'][l][1])
   wb.append(dict(link=l,category=cat,g=mm,center_mm=fmt(cm),J_at_link_COM_gmm2=fmt(pack(J)),J_intrinsic_gmm2=fmt(pack(jj))))
 write('Checks/M3_Contributions.csv',wb)
 mat=[]
 for name,items in groupby(sorted(part,key=lambda r:(r['material'],r['basis'])),key=lambda r:(r['material'],r['basis'])):
  z=list(items);mat.append(dict(material=name[0],basis=name[1],rows=len(z),**{k:sum(float(r[k]) for r in z) for k in ('raw_g','min_g','nominal_g','max_g')},measured='없음',notes=z[0]['note']))
 write('Material_Assumptions.csv',mat)
 for l in ['l_hip_yaw','l_thigh','l_shank','l_foot','r_shank','torso','head']:
  print(l,' '.join('%s %.2f'%(k,b[l][0]) for k,b in list(v.items())[:4]),'M2/X COM diff %.3f'%np.linalg.norm(v['M2'][l][1]-v['N2_X'][l][1]),'J',(v['M2'][l][2].diagonal()/v['N2_X'][l][2].diagonal()).round(3))
 # Separate translation and intrinsic moment changes for the original cloth aggregation.
 account=[r for r in read(root/'References/account.csv') if r['key']=='N2']
 bridges=[]
 for l in [s+'_'+k for s in 'lr' for k in ('shank','thigh','hip_yaw','foot','ankle')]:
  seq=[r for r in account if r['link']==l]
  a=[(float(r['g']),jl(r['xyz']),unpack(jl(r['I6'])*1e9)) for r in seq]
  g0,c0,j0=v['N2_X'][l]
  for group,est in [('X_lower_only',a[:1]),('X_full',a),('W_full',[v['N2_W'][l]]),('M2_full',[v['M2'][l]]),('M3_full',[v['M3'][l]])]:
   g,c,j=combine(est)
   bridges.append(dict(link=l,group=group,g=g,world_COM_mm=fmt(c),distance_to_X_mm=np.linalg.norm(c-c0),Jc_gmm2=fmt(pack(j)),J_ratio_X=fmt(j.diagonal()/j0.diagonal())))
  if len(a)>1:assert np.linalg.norm(combine(a)[1]-c0)<.002
  for rules in [['structure','servo','fastener'],['structure','servo','fastener','cables']]:
   est=[(float(r['nominal_g']),vec(r['neutral_COM_mm']),unpack(vec(r['Jc_gmm2'])))for r in part if r['link']==l and r['category'] in rules]
   g,c,j=combine(est);bridges.append(dict(link=l,group='M3_'+rules[-1],g=g,world_COM_mm=fmt(c),distance_to_X_mm=np.linalg.norm(c-c0),Jc_gmm2=fmt(pack(j)),J_ratio_X=fmt(j.diagonal()/j0.diagonal())))
 write('Checks/O21_Bridge.csv',bridges)
 # Old XML lineages. Reconcile each actual total, don't compare a hardware subtotal against dressed models.
 cloth=sum(float(r['g']) for r in account if r['category'] in ('legs','garment'))
 bridge=[]
 for tag,file in [('Phase4','Phase4_Integrated_Robot_Optimization/Simulation_Models/N2_H1.xml'),('3C','Phase3C_N2_Detailed_Engineering/Models/N2_C.xml')]:
  f=root.parent/file;m=mj.MjModel.from_xml_path(str(f));g=m.body_mass.sum()*1000
  bridge.append(dict(version=tag,g=g,body_costume_g=cloth,excl_body_costume_g=g-cloth,scope='garment + legs proxy',source=file,sha256=sha(f)))
 for tag,b in v.items():
  g=b['TOTAL'][0]
  field={'M4_light':'min_g','M4_dense':'max_g'}.get(tag,'nominal_g')
  cg=cloth if tag.startswith('N2_') else sum(float(r['max_g' if tag=='M4_heavyTop' and r['link'] in ('head','torso') else field]) for r in part if r['part'].startswith('costume_'))
  bridge.append(dict(version=tag,g=g,body_costume_g=cg,excl_body_costume_g=g-cg,scope='garment + legs proxy' if tag.startswith('N2_') else 'costume_CS_*',source='Models/'+tag+'.xml',sha256=sha(M/(tag+'.xml'))))
 write('Checks/Version_Scope.csv',bridge)
 print('scope',[(x['version'],round(x['g'],2),round(x['body_costume_g'],3)) for x in bridge[:6]])
def kinematic():
 m=model('M3');d=mj.MjData(m);mj.mj_forward(m,d)
 matrix=read(D/'Joint_Motor_Map_5A9.csv')
 drives=load(D/'verify_5A8_20261215_220736.json')['drive']['rows']
 bodies,orig=native('M3');spec=load(F/'M3.json');fk=Body(spec);allj=spec['joints']
 rows=[];errs=[]
 for x in matrix:
  name=x['mjcf'];j=m.joint(name);idx=j.id;i=int(m.jnt_bodyid[idx]);p=jl(x['origin_mm']);v=jl(x['axis']);r=jl(x['range_deg'])
  a=allj.index(name);act=m.actuator(name);pack=cfg['packages']['B'][a] if a<13 else 'C330'
  test=[u for u in drives if u['joint']==x['joint'] and u['cmd_deg']]
  assert test
  ed=max(abs(u['axis_dot']*u['meas_deg']-u['cmd_deg'])for u in test)
  sub=dict(joint=name,parent=m.body(m.body_parentid[i]).name,child=m.body(i).name,motor=x['motor'],generator=pack,
    actor_axis_0based=a if a<13 else 'aux',qaddr=int(j.qposadr[0]),vaddr=int(j.dofadr[0]),actuator=act.id,origin_mm=fmt(p),axis=fmt(v),rom_deg=fmt(r),zero_rad=m.qpos0[int(j.qposadr[0])],
    pivot_err_mm=np.linalg.norm(d.xanchor[idx]*1000-p),axis_error=np.linalg.norm(d.xaxis[idx]-v),limit_err_deg=np.max(np.abs(np.rad2deg(j.range)-r)),drive_tests=len(test),archived_signed_err_deg=ed)
  match=(x['parent']==sub['parent'] and x['child']==sub['child'] and sub['zero_rad']==0 and act.trnid[0]==idx and act.id==a and
    max(sub['pivot_err_mm'],sub['axis_error'],sub['limit_err_deg'],ed)<1e-4 and x['motor'].startswith({'XL':'XL430','XC':'XC430','M210':'XM430-W210','C330':'XC330'}[pack]))
  assert match,sub
  rows.append(dict(**sub,match=match))
 write('Joint_Kinematics_Audit.csv',rows)
 rng=np.random.default_rng(601);ref=load(D/'verify_5A8_20261215_220736.json')['combo']['poses']
 pcs=[r for r in read(root/'Part_To_Link_Mapping.csv') if float(r['nominal_g'])>0]
 px=np.array([vec(r['neutral_COM_mm']) for r in pcs]);pid=np.array([m.body(r['link']).id for r in pcs])
 rel=px-np.array([orig[r['link']] for r in pcs])
 wt=np.array([float(r['nominal_g'])for r in pcs])
 for it in range(1+len(ref)+128):
  d.qpos[:]=m.qpos0;tf={'pelvis':(np.eye(3),np.zeros(3))}
  for x in matrix:
   n=x['mjcf'];j=m.joint(n);lo,hi=jl(x['range_deg'])
   theta=0 if it==0 else ref[it-1]['angles'].get(x['joint'],0.) if it<=len(ref) else rng.uniform(lo,hi)
   d.qpos[int(j.qposadr[0])]=np.deg2rad(theta)
   U,t=tf[x['parent']];p=jl(x['origin_mm']);A=Rotation.from_rotvec(np.deg2rad(theta)*jl(x['axis'])).as_matrix()
   tf[x['child']]=(U@A,t+U@(p-A@p))
  tf['head']=tf['torso'];mj.mj_forward(m,d)
  P=np.array([tf[m.body(i).name][0] for i in range(1,18)])
  t=np.array([tf[m.body(i).name][1] for i in range(1,18)])
  xx=np.einsum('nij,nj->ni',P[pid-1],px)+t[pid-1]
  refx=d.xpos[pid]*1000+np.einsum('nij,nj->ni',d.xmat[pid].reshape(-1,3,3),rel)
  im=d.site('imu').xmat.reshape(3,3);q=d.qpos[[m.joint(k).qposadr[0] for k in allj]]
  feet,com,imu=fk.forward(q[None],im[None])
  foot=np.array([[d.site(s+'_sole_corner_'+str(k)).xpos for k in range(4)]for s in 'lr'])
  item=dict(pose='neutral' if it==0 else ref[it-1]['pose'] if it<=len(ref) else 'random_'+str(it),q_rad=fmt(q),
    rot_max=np.max(abs(P-d.xmat[1:].reshape(-1,3,3))),part_centroid_err_mm=np.linalg.norm(xx-refx,axis=1).max(),parts_com_err_mm=np.linalg.norm(wt@xx/wt.sum()-1000*d.subtree_com[0]),
    estimator_com_err_mm=np.linalg.norm(com-d.subtree_com[0])*1000,imu_err_mm=np.linalg.norm(imu-d.site('imu').xpos)*1000,sole_err_mm=np.max(abs(feet-foot))*1000)
  errs.append(item)
 write('Checks/FK_Independent.csv',errs)
 print('FK poses',len(errs),{k:max(r[k] for r in errs)for k in list(errs[0])[2:]})
 assert max(max(list(r.values())[2:]) for r in errs)<1e-4
if __name__=='__main__':
 gtable();kinematic()
