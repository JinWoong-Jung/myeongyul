"""Measure locked controllers with new paired seeds. Never use test results to tune."""
from optimize import *
def locked(code):
    cfg=json.loads((ROOT/'configs'/f'{code}.json').read_text())
    assert cfg['test_seeds']==TEST and not set(TEST).intersection(TRAIN+[VALID])
    return np.array([cfg['parameters'][k] for k in PARAM])
def ablate(code,p):
    par={'selected':p,'command_only':baseline(code),'no_width_roll':p.copy(),'no_pitch_residual':p.copy(),
        'original_pd':p.copy(),'no_velocity_feedback':p.copy(),'fixed_1p5Hz':p.copy()}
    par['command_only'][0]=p[0]
    par['no_width_roll'][5:8]=0
    par['no_width_roll'][21]=0
    par['no_pitch_residual'][8:19]=0
    par['original_pd'][3:5]=1
    par['no_velocity_feedback'][19:21]=0
    par['fixed_1p5Hz'][1]=1.5
    for factor in [.90,.95,1.05,1.10]:
        par['x'+str(factor)]=p.copy()
        par['x'+str(factor)][0]*=factor
    result=[]
    cohort=[(m,241081,l) for m in [0,1,2] for l in [0,1]]
    keys=list(par)
    for i in range(0,len(keys),3):
        chosen=keys[i:i+3]
        records=sim(code,np.repeat([par[k] for k in chosen],6,axis=0),cohort*len(chosen),12.)
        for j,r in enumerate(records):
            key=chosen[j//6]
            result.append(dict(change=key,command=par[key][0],**r))
    co.write(D/f'ablation_{code}.csv',result)

def detail(r,trial,save):
    h=r.pop('trace')
    pose=r.pop('pose')
    ns=len(h['q'])
    if save:
        np.savez_compressed(ROOT/'evidence'/(trial+'.npz'),qpos=h['qpos'][::5],com=h['com'][::5],grf=h['grf'][::5],
            feet=pose[:,4:6],phase=pose[:,6:8],gap=h['gap'][::5],hit=h['hit'][::5])
    info=dict(variant=MOTORS[r['code']],voltage=11.024,trial=trial)
    e=engine(r['code'],6)
    stats=x.stats(e,h,info,None,None,r['complete'])[0]
    stats.pop('speed_m_s')
    r.update(stats)
    sl=slice(1500 if ns>1550 else 0,None)
    r['track_rms_deg']=x.rms(np.degrees(h['target'][sl]-h['q'][sl])).mean()
    r['max_lat_m']=np.max(abs(h['com'][:,0]-h['com'][0,0]))
    r['full_speed']=(h['com'][0,1]-h['com'][-1,1])/((ns-1)*.002)
    c=h['grf']/(r['kg']*9.81)
    contact=c>=.05
    foot=np.stack([h['sensor'][:,e.layout.sensor[s+'_pos']] for s in 'lr'],axis=1)
    vel=np.stack([h['sensor'][:,e.layout.sensor[s+'_linvel']] for s in 'lr'],axis=1)
    bad=np.flatnonzero((h['gap'][:,0]<-.00005)|(h['hit'][:,0]>.1))
    r['interference_s']=bad[0]*.002 if len(bad) else np.nan
    if len(bad):
        a=bad[0]
        r.update(first_phase_deg=np.degrees(pose[a//10,6]),first_double=int(contact[a].all()),
            first_sep_mm=abs(foot[a,0,0]-foot[a,1,0])*1000,
            first_fore_mm=abs(foot[a,0,1]-foot[a,1,1])*1000,
            first_roll_l_deg=np.degrees(h['q'][a,2]),first_roll_r_deg=np.degrees(h['q'][a,8]))
    if not r['complete']:return
    r['weight_check']=c[1500:].sum(1).mean()
    r['pelvis_z_mm']=1000*np.ptp(h['qpos'][1500:,2])
    r['double_pct']=contact[1500:].all(1).mean()*100
    r['air_pct']=(~contact[1500:].any(1)).mean()*100
    r['foot_sep_p05_mm']=np.percentile(abs(foot[1500:,0,0]-foot[1500:,1,0])*1000,5)
    peaks=[]
    for side in [0,1]:
        ev=[(a,b) for a,b in met.events(contact[:,side]) if a>=1500]
        for a,b in ev:
            j=4+6*side
            peaks.append(dict(trial=trial,foot='LR'[side],t=a*.002,impact=c[a:min(b,a+15),side].max(),
                down20=-vel[a-10,side,2],knee_deg=np.degrees(h['q'][a,j]),knee_vel=h['dq'][a,j],
                pitch_deg=np.degrees(h['q'][a,j-1]),ankle_deg=np.degrees(h['q'][a,j+1]),
                com_down20=(h['com'][a-10,2]-h['com'][a,2])/.02,
                width_mm=1000*abs(foot[a,0,0]-foot[a,1,0]),forward_mm=1000*abs(foot[a,0,1]-foot[a,1,1])))
        for k in range(8):
            phase=(pose[:,6+side]+np.pi)%(2*np.pi)
            mask=np.repeat((phase>=k*np.pi/4)&(phase<(k+1)*np.pi/4),10)
            mask[:1500]=False
            if not mask.any():continue
            for offset,name in [(2,'hip_roll'),(3,'hip_pitch'),(4,'knee'),(5,'ankle_pitch')]:
                j=offset+6*side
                phases.append(dict(trial=trial,foot='LR'[side],bin=k,joint=name,
                    support_pct=100*contact[mask,side].mean(),angle_deg=np.degrees(h['q'][mask,j].mean()),
                    velocity=h['dq'][mask,j].mean(),torque=x.rms(h['applied'][mask,j]),
                    sat_pct=100*np.mean(abs(h['raw'][mask,j]-h['applied'][mask,j])>1e-5),
                    down=-vel[mask,side,2].mean(),width_mm=np.mean(abs(foot[mask,0,0]-foot[mask,1,0]))*1000))
    events.extend(peaks)
    if peaks:
        for key in ['down20','knee_deg','com_down20','width_mm','forward_mm']:
            r[key]=np.mean([z[key] for z in peaks])
        assert abs(np.percentile([z['impact'] for z in peaks],95)-r['impact'])<1e-4
def test(code):
    global events,phases
    p=locked(code)
    events=[];phases=[];x.joints=[]
    result=[]
    cohort=[(m,s,l) for m in [0,1,2] for s in TEST for l in [0,1]]
    for mode,params in [('before',baseline(code)),('after',p)]:
        for i in range(0,30,6):
            rows=sim(code,np.tile(params,(6,1)),cohort[i:i+6],20.,True)
            for r in rows:
                trial=f"{code}_{mode}_{r['mass']}_{r['seed']}_{r['lead']}"
                detail(r,trial,r['mass']=='rep' and r['seed']==TEST[0] and r['lead']==0)
                result.append(dict(trial=trial,mode=mode,**r))
        print(code,mode,[(key,round(float(np.nanmean([r[key] for r in result[-30:]])),4)) for key in ['complete','geom','safe','pass040','speed','impact','hp']],flush=True)
    for name,rows in [('events',events),('phase',phases),('joints',x.joints),('test',result)]:
        co.write(D/f'{name}_{code}.csv',rows)
if __name__=='__main__':
    (ROOT/'evidence').mkdir(exist_ok=True)
    for code in sys.argv[2:]:
        while not (ROOT/'configs'/f'{code}.json').exists():time.sleep(3)
        if sys.argv[1]=='ablate':ablate(code,locked(code))
        else:test(code)

