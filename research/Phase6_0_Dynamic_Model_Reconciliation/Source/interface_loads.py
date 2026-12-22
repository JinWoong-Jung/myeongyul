"""Shift resultant section reactions to the 5A9 fastener group centroids. No individual bolt split."""
from geometry import *
from scipy.spatial.transform import Rotation
def run():
 d=root/'Load_Handoff'
 all_links=read(root/'COM_Reconciliation.csv');masses=read(root/'Mass_Reconciliation.csv')
 h={x['part']:vec(x['neutral_COM_mm']) for x in read(root/'Part_To_Link_Mapping.csv') if float(x['nominal_g'])>0}
 # y=-1.15 is the axial centre of the pair of transverse neck fasteners.
 screws=[(k,v)for k,v in h.items() if k.startswith('EX_N02_M3x30_')]
 waist=[(k,v)for k,v in h.items()if k.startswith('Lower_fasteners_')and k[-3:]in ('014','022','028','071')]
 assert len(screws)==2 and len(waist)==4
 groups={'neck':screws,'torso_yaw':waist}
 points={k:np.mean([v for n,v in a],axis=0)*.001 for k,a in groups.items()}
 write(d/'Fastener_Datums.csv',[dict(location=k,neutral_mm=fmt(1000*points[k]),screws=' | '.join(n for n,v in g))for k,g in groups.items()])
 events=[];valid=[];comps=[]
 for r in read(d/'Index.csv'):
  key=r['id'];z=np.load(d/(key+'.npz'))
  m={x['link']:dict(neutral_COM_mm=x['world_mm'],g=next(a['g']for a in masses if a['model']==r['model'] and a['link']==x['link']))for x in all_links if x['model']==r['model']}
  t=z['time_s'];q=z['qpos'].astype(float);p=q[:,:3];base=Rotation.from_quat(np.roll(q[:,3:7],-1,axis=1));rot=base*Rotation.from_rotvec(q[:,7:8]*np.eye(3)[2])
  waist_world=p+base.apply([0,0,.3009])
  arr=[t];cols=['time_s']
  head=waist_world+rot.apply(vec(m['head']['neutral_COM_mm'])*.001-[0,0,.3009])
  mh=float(m['head']['g'])*.001
  # Check low-frequency impulse balance independently for the head COM over the interior interval.
  velocity=np.gradient(head,.002,axis=0)
  impulse=np.sum(z['F_N'][1:-1,15].astype(float)-[0,0,mh*9.81],axis=0)*.002
  valid.append(dict(id=key,duration_s=len(t)*.002,samples=len(t),max_active_contacts=int(float(r['peak_ncon'])),
    foot_vertical_difference_N=r['GRF_check_N'],mean_neck_Fz_N=z['F_N'][:,15,2].mean(),head_mg_N=mh*9.81,
    free_root_RNE_max_mixed=r['root_residual_max'],head_impulse_error_Ns=np.linalg.norm(impulse-mh*(velocity[-2]-velocity[1]))))
  for k in ['torso_yaw','neck']:
   j=list(z['locations']).index(k)
   # Transmitted to the distal body. Waist centre expressed on pelvis to keep the base datum explicit.
   pt=waist_world+(rot if k=='neck' else base).apply(points[k]-[0,0,.3009])
   F=z['F_N'][:,j].astype(float);T=z['M_Nm'][:,j]+np.cross(z['application_m'][:,j]-pt,F)
   f_local=rot.inv().apply(F);t_local=rot.inv().apply(T)
   for name,v in [('p_world',pt),('F_world',F),('M_world',T),('F_torso',f_local),('M_torso',t_local)]:
    arr.append(v);cols.extend([k+'_'+name+'_'+u for u in 'xyz'])
   windows=[('active',0,36)]+[('restart'+str(i),i,i+2) for i in (10,20,30)]
   if int(r['complete'])==0:windows.append(('last_500ms',len(t)/500-.5,len(t)/500))
   for win,lo,hi in windows:
    ix=np.flatnonzero((t>=lo)&(t<hi))
    if not len(ix):continue
    for typ,v in [('N',F),('Nm',T)]:
     norms=np.linalg.norm(v[ix],axis=1);u=ix[norms.argmax()]
     events.append(dict(case=key,location=k,window=win,unit=typ,max_norm=max(norms),time_s=t[u],
       F_N=fmt(F[u]),M_Nm=fmt(T[u]),application_m=fmt(pt[u]),F_local_N=fmt(f_local[u]),M_local_Nm=fmt(t_local[u])))
  np.savetxt(d/(key+'_mounts.csv'),np.column_stack(arr),fmt='%.9g',header=','.join(cols),delimiter=',',comments='')
 write(d/'Mount_Peaks.csv',events);write(d/'Validation.csv',valid)
 for s in ['35','40']:
  print('M3 restart',s,[(k,typ,round(max(x['max_norm']for x in events if 'M3_'in x['case']and x['case'].endswith(s)and x['location']==k and x['unit']==typ and x['window'].startswith('restart')),4)) for k in groups for typ in ['N','Nm']])
 print('error',max(r['head_impulse_error_Ns'] for r in valid),'contact',max(r['max_active_contacts']for r in valid))
if __name__=='__main__':run()
