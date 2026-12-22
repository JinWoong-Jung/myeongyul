from motion35 import *
import pandas as pd,xml.etree.ElementTree as ET
dest=R/'tables';dest.mkdir(exist_ok=True)
def write(a,n):a.to_csv(dest/(n+'.csv'),index=False,encoding='utf-8-sig')
opts=pd.read_csv(W/'K210_040_Phase1/motor_options.csv').set_index('pack')
packages=dict(zip('ABCDE',['stock','HP_XC','HP_350','HP_210','HP_XC_AP']))
def read(n):
    df=pd.read_csv(D/(n+'.csv'));df['ok']=df.route*df.reserve
    return df
df=pd.concat([read('matched'),read('extra_matched')],ignore_index=True)
df['cost']=[opts.loc[packages[c],'delta_KRW'] for c in df.code]
df['added_g']=[opts.loc[packages[c],'with_fittings_delta_g'] for c in df.code]
stats=df.groupby('name').agg({k:'sum' if k in ['complete','route','reserve','ok','goal'] else 'mean' for k in 'cost added_g kg speed complete route reserve ok goal impact whole_p95 max_sat hp ap hr knee knee_p05 knee_mean inward95 tilt_deg tilt_max lat_max power amps peak_A yaw_rms roll_rms flex acc osc_mm stride_m hip_rms_deg ankle_rms_deg'.split()})
for name,key,fn in [('sd','speed','std'),('min_v','speed','min'),('max_v','speed','max'),('worst_p95','impact','max'),('min_gap','gap_mm','min'),('max_s','max_sat','max'),('max_lat','lat_max','max')]:stats[name]=df.groupby('name')[key].agg(fn)
stats['motor_KRW']=1554300+stats.cost
stats['repeated']=stats.ok==30
def front(data,keys):
    v=data[keys].to_numpy()
    return [not ((v<=x).all(axis=1)&(v<x).any(axis=1)).any() for x in v]
p=stats.assign(inv_v=-stats.speed,miss=30-stats.ok)
obj=['cost','inv_v','miss','inward95']
stats['pareto']=front(p,obj)
stats['eligible_front']=False
stats.loc[p.repeated,'eligible_front']=front(p[p.repeated],obj)
write(stats.reset_index(),'frontier')
print(stats[['speed','sd','worst_p95','max_s','min_gap','ok','goal','pareto','eligible_front']].round(4))
def brief(a):
    out=[]
    for tag,g in a.groupby(['code','name']):
        out.append(dict(code=tag[0],name=tag[1],n=len(g),complete=g.complete.sum(),route=g.route.sum(),reserve_route=g.ok.sum(),goal=g.goal.sum(),**g[g.complete==1][['speed','impact','max_sat','inward95','power']].mean().to_dict()))
    return pd.DataFrame(out)
write(brief(pd.concat([read(p.stem) for p in D.glob('test_*.csv')]+[read(p.stem) for p in D.glob('derate_*.csv')]+[read('interpolation').query("scenario=='lag2'")])),'boundary')
ch=read('challenge');ch['target_ok']=ch.ok*((ch.speed-ch.target_mps).abs()<=.01)
ch.loc[ch.complete==0,['speed','impact','max_sat']]=np.nan
write(ch.groupby(['code','target_mps']).agg({'complete':'sum','route':'sum','ok':'sum','target_ok':'sum','speed':'mean','impact':'mean','max_sat':'mean'}).reset_index(),'challenge')
st=pd.concat([read('stress'),read('stress2')])
write(st[st.scenario!='cycle'].groupby(['policy','scenario']).agg({'complete':'sum','route':'sum','ok':'sum','goal':'sum','speed':'mean','impact':'mean','max_sat':'mean'}).reset_index(),'stress')
rs=read('restart')
write(rs.groupby(['policy','lead'])[['complete','stop_ok','strict']].sum().reset_index(),'restart')
print(st.groupby(['policy','scenario']).ok.sum().unstack().to_string())
print(rs.groupby(['policy','lead']).strict.sum())
for title,t in [('straight',df),('perturbation',st),('restart',rs)]:
    flags={'fall':t.complete==0,'geometry':t.geom==0,'shock':(t.impact>1.8)|(t.whole_p95>1.8),'path':t.lat_max>.1,'attitude':(t.tilt_deg>12)|(t.tilt_max>20),'saturation':t.reserve==0}
    if title=='restart':flags.update(stop=t.stop_ok==0,segment=t.strict==0)
    t['causes']=[' '.join(k for k in flags if flags[k].iloc[i]) for i in range(len(t))]
    write(t[t.causes!=''],title+'_failures')
names=['torso_yaw']+[side+'_'+key for side in 'lr' for key in ['hip_yaw','hip_roll','hip_pitch','knee','ankle_pitch','ankle_roll']]
limits={j.attrib['name']:np.degrees(np.fromstring(j.attrib['range'],sep=' ')) for j in ET.parse(V/'models/K210_rep.xml').iter('joint') if j.get('name') in names}
rows=[];posture=[]
for k in sorted(read('matched').name.unique()):
    z=dict(np.load(T/('final_'+k+'_500.npz')))
    j=z['joint_wrench_anchor_axis'].reshape(-1,13,12)
    force,moment,anchor,ax=np.split(j,4,axis=2)
    def off(u):return np.linalg.norm(np.cross(u,ax),axis=2)
    r=off(force);h=abs((force*ax).sum(2));b=off(moment)
    dv=np.where(z['raw']>0,z['upper']-z['raw'],z['raw']-z['lower'])
    for idx,n in enumerate(names):
        lo,hi=limits[n];a=np.degrees(z['q'][:,idx])
        row=dict(policy=k,joint=n,lo_deg=a.min(),hi_deg=a.max(),model_lo=lo,model_hi=hi,margin_deg=min(a.min()-lo,hi-a.max()))
        for key,y in [('radial_N',r),('axial_N',h),('bend_Nm',b),('drive_Nm',abs(z['applied'])),('demand_Nm',abs(z['raw'])),('omega_rad_s',abs(z['dq']))]:
            row[key+'_p95']=np.percentile(y[:,idx],95);row[key+'_max']=np.max(y[:,idx])
        row.update(ts_margin_P05_Nm=np.percentile(dv[1500:,idx],5),ts_clip_pct=100*(dv[1500:,idx]<-1e-5).mean())
        rows.append(row)
    clip=np.load(E/('final_'+k+'.npz'))
    q=clip['qpos'][150:,10:].reshape(-1,2,6)
    yaw,roll,pitch,knee=q[:,:,:4].transpose(2,0,1)
    dr=np.cos(yaw)*np.sin(roll)*(-24-77.5*np.cos(pitch))
    dy=-np.sin(yaw)*(-16.8+77.5*np.sin(pitch))
    span=105+(dr+dy).sum(1);tight=span<=np.percentile(span,5)
    contacts=clip['grf'][1509::10]>=.05
    for name,mask in [('all',np.ones(len(q),bool)),('narrow',tight),('double',contacts.sum(1)==2),('single',contacts.sum(1)==1)]:
        if not mask.any():continue
        posture.append(dict(policy=k,window=name,n=int(mask.sum()),span=span[mask].mean(),yaw_term=dy[mask].sum(1).mean(),roll_term=dr[mask].sum(1).mean(),flex=np.degrees(knee[mask]).mean(),knee_bend_Nm=b[1509::10][:,[4,10]][mask].max(1).mean(),knee_radial_N=r[1509::10][:,[4,10]][mask].max(1).mean(),com_z=clip['com'][150:,2][mask].mean()))
    assert abs(np.percentile(span,5)-df[(df.name==k)&(df.seed==35801)&(df.mass=='rep')&(df.lead==0)].knee_p05.iloc[0])<.001
write(pd.DataFrame(rows),'joint_loads');write(pd.DataFrame(posture),'posture')
print(pd.DataFrame(posture).query("window=='narrow'").round(3).to_string(index=False))

