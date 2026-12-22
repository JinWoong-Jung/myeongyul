"""Paired V1 motor screening, frozen policy and original native servo."""
import sys, os, json, csv, hashlib, functools, time
from pathlib import Path
OUT=Path(__file__).resolve().parents[1]
W=OUT.parent
P=W/'Myeongyul_Part6_3_1_K210_Gait_Stability_Optimization'
V=W/'Myeongyul_Part6_4_Final_Engineering_Integration_V1'
S=W/'Part6_2_Posture_and_Motor_CoOptimization'
D=OUT/'data'
D.mkdir(exist_ok=True)
os.environ['MPLCONFIGDIR']=str(W/'p631scratch/mpl')
sys.path.insert(0,str(P/'scripts'))
import rollout as ro, engine as eng, common631 as co, metrics as met
from engine import np,mj,mod,names
label='pathB_5000k'
co.path_for=lambda _: P/'checkpoints/pathB_5000k.pt'
ro.actor=functools.lru_cache(None)(co.actor)
mapping=co.read_calibration(P/'configs/calibration/pathB_5000k.json')['mapping']
seeds=co.PROTO['holdout_seeds']
configs={'stock':{},'HP_XC':{'hip_pitch':'XC'},'HP_210':{'hip_pitch':'M210'},
         'HP_350':{'hip_pitch':'M350'},'AP_210':{'ankle_pitch':'M210'},
         'HR_210':{'hip_roll':'M210'},'HP_XC_AP':{'hip_pitch':'XC','ankle_pitch':'M210'},
         'HP_210_AP':{'hip_pitch':'M210','ankle_pitch':'M210'},
         'HP_XC_HR':{'hip_pitch':'XC','hip_roll':'M210'},
         'HP_210_HR':{'hip_pitch':'M210','hip_roll':'M210'}}
base=mod.motors('K210')
for name,changes in configs.items():
    mod.PACK[name]={'knee':'M210',**changes}
mod.OUT=S
assert mod.motors('stock')==base
mjversion=mj.__version__
assert mjversion=='3.14.0'
price={r['code']:int(r['KRW_VAT_included_each']) for r in co.rows(S/'data/motor_price_registry.csv')}
def diff(pkg):
    return [item for item in mod.change_list(pkg) if item[0][2:] in configs[pkg]]
@functools.lru_cache(32)
def make(pkg,mass,cond):
    m=mj.MjModel.from_xml_path(str(V/'models'/('K210_'+mass+'.xml')))
    d=mj.MjData(m)
    mj.mj_forward(m,d)
    mass0=m.body_mass.sum()
    for joint,link,p,dm,fit,I in diff(pkg):
        body=m.body(link).id
        local=d.xmat[body].reshape(3,3).T@(p-d.xpos[body])
        mod.pointmass(m,link,[(dm,local,I),(fit,local,0)])
        if cond in ('rotor65','rotor150'):
            m.dof_armature[m.joint(joint).dofadr[0]]*=.65 if cond=='rotor65' else 1.5
    assert abs(m.body_mass.sum()-mass0-sum(dm+fit for _,_,_,dm,fit,_ in diff(pkg)))<1e-9
    mj.mj_setConst(m,mj.MjData(m))
    return m
def rms(x):return np.sqrt(np.mean(x*x,axis=0))
def stats(e,h,c,mode,detect,survives):
    raw,applied,dq,q,target,lo,hi=[h[k] for k in ('raw','applied','dq','q','target','lower','upper')]
    codes=mod.motors(c['variant'])
    imax=np.array([mod.SPEC[k][2] for k in codes])
    stall=np.array([mod.SPEC[k][1] for k in codes])
    idle=np.array([{'XL':.15,'XC':.06,'M210':.08,'M350':.08}[k] for k in codes])
    current=abs(applied)*imax/stall
    voltage=c['voltage']
    mech=np.maximum(applied*dq,0)
    low=(mech+current**2*11.1/imax)/voltage
    rail=low+mech*(1/.65-1)/voltage+idle
    leg=np.maximum(rail[:,1:7].sum(1),rail[:,7:].sum(1))
    row=dict(bus13_mean_A=rail.sum(1).mean(),bus13_peak_A=rail.sum(1).max(),low13_mean_A=low.sum(1).mean(),
        peak_leg_A=leg.max(),leg_above_2p5_ms=met.longest(leg>2.5),mean13_W=rail.sum(1).mean()*voltage,
        heat13_A2=(current**2).sum(1).mean(),tx_error_Nm=h['transmission_error'].max(),
        rom_excess_deg=np.degrees(np.maximum(np.maximum(e.lim[:,0]-q,q-e.lim[:,1]),0).max()))
    row['safe_geometry']=int(h['gap'].min()>=-.00005 and h['hit'].max()<=.1 and row['rom_excess_deg']<=2)
    steady=len(q)>1501
    sl=slice(1500 if steady else 0,None)
    row['speed_m_s']=-(h['com'][-1,1]-h['com'][1500,1])/((len(q)-1501)*.002) if steady else np.nan
    for j,n in enumerate(names):
        r=raw[sl,j];a=applied[sl,j];v=dq[sl,j]
        clip=abs(r-a)>1e-5
        avail=np.where(r>=0,hi[sl,j],-lo[sl,j])
        use=abs(r)>.05
        deficit=(avail-abs(r))[use]
        joints.append(dict(trial=c['trial'],joint=n,motor=codes[j],window='post3' if steady else 'startup',
            rms_req_Nm=rms(r),rms_applied_Nm=rms(a),p99_req_Nm=np.percentile(abs(r),99),
            omega_p99_rad_s=np.percentile(abs(v),99),sat_pct=100*clip.mean(),drive_clip_pct=100*(clip&(v*r>=0)).mean(),
            brake_clip_pct=100*(clip&(v*r<0)).mean(),sat_longest_ms=met.longest(clip),
            margin_p05_Nm=np.percentile(deficit,5) if len(deficit) else np.nan,
            track_rms_deg=rms(np.degrees(target[sl,j]-q[sl,j])),current_rms_A=rms(current[sl,j]),
            overspeed_pct=100*(abs(v)>e.free[j]*e.par[0,3]*e.par[0,8]).mean()))
    return row,[],[],[]
ro.metrics=stats
ro.savejson=lambda *args:None
ro.TMP=ro.ROOT=W/'k210_temp'
ro.TMP.mkdir(exist_ok=True)
def heading_feedback():
    """Zero-order yaw reference at reset, 0.20 s smoothing. No action offsets."""
    reference=None
    smooth=0.
    def observe(e,reading,cmd,last,phase,air):
        nonlocal reference,smooth
        if reference is None:
            reference=reading.yaw.copy()
        diff=reading.yaw-reference
        angle=np.arctan2(np.sin(diff),np.cos(diff))
        smooth=.9*smooth+.1*angle
        adjusted=cmd.copy()
        adjusted[:,2]=np.clip(-1.2*smooth,-.32,.32)
        return eng.observation(e,reading,adjusted,last,phase,air)
    return observe
def run(pkg,group,commands,cohort,cond='nominal',batch=3):
    global joints
    dest=D/(group+'_'+pkg+'.csv')
    jd=D/(group+'_'+pkg+'_joints.csv')
    if dest.exists() and jd.exists():return
    ro.plant=lambda mass,cond,seed:make(pkg,mass,cond)
    eng.envelope=lambda _:mod.envelope(pkg)
    cases=[];joints=[];out=[]
    for u in commands:
        for mass,s,l in cohort:
            trial=f'{group}_{pkg}_{u:.7f}_{mass}_{s}_{l}'
            cases.append(ro.case(goal=.2 if u==mapping[-1] else .4,internal=u,seed=s,lead=l,mass=mass,variant=pkg,trial=trial,cond=cond))
    for k in range(0,len(cases),batch):
        ro.observation=heading_feedback() if group.startswith('yaw') else eng.observation
        rows=ro.runs_one(label,cases[k:k+batch],mapping,'holdout_'+group,True)
        for r in rows:
            r['pack']=pkg
            r['speed_pass']=int(r['complete'] and r['safe_geometry'] and abs(r['speed_m_s']-r['goal'])<=r['goal']*.1)
            r['impact_pass']=int(r['speed_pass'] and r['impact_30ms_p95_BW']<=1.8)
            for key in ('leg_peak_A_50Hz','winding_I2t_A2s_50Hz','case_id','achieve_020','small_recovered','stop_success'):
                r.pop(key,None)
            out.append(r)
    co.write(jd,joints);co.write(dest,out)
    print(group,pkg,len(out),[(round(u,4),sum(r['complete'] for r in out if r['internal']==u),[round(float(r['speed_m_s']),3) for r in out if r['internal']==u and r['complete']][:3]) for u in commands],flush=True)
def cohort(masses,ss):
    return [(m,s,l) for m in masses for s in ss for l in (0,1)]
if __name__=='__main__':
    small=cohort(['rep'],[631151])
    full=cohort(['rep','min','max'],seeds)
    if sys.argv[1]=='screen':
        run('stock','repro',[mapping[-1]],full)
        ref=co.rows(V/'data/gait/V1_nominal.csv')
        got=co.rows(D/'repro_stock.csv')
        assert len(got)==len(ref)==30
        check=[]
        for a,b in zip(ref,got):
            assert all(a[k]==b[k] for k in ['mass','seed','lead'])
            check.append(dict(trial=b['trial'],**{k:abs(float(a[k])-float(b[k])) for k in ['speed_m_s','complete','safe_geometry','hip_pitch_sat_pct','impact_30ms_p95_BW','kg']}))
        co.write(D/'reproduction_delta.csv',check)
        print('repro max', {k:max(x[k] for x in check) for k in check[0] if k!='trial'},flush=True)
        assert max(x['speed_m_s'] for x in check)<1e-5
        for pkg in configs:
            run(pkg,'screen',[mapping[-1],.48,.54,.586129,.65,2*mapping[-1]],small,batch=4)
    if sys.argv[1]=='repeat':
        for pkg in sys.argv[2:]:
            run(pkg,'repeat',[float(x) for x in os.environ['COMMANDS'].split(',')],full,batch=6)
    if sys.argv[1]=='yaw':
        for pkg in sys.argv[2:]:
            run(pkg,'yawScreen',[.586129,.65,2*mapping[-1]],small,batch=6)
    if sys.argv[1]=='confirm':
        for pkg in sys.argv[2:]:
            run(pkg,'yawConfirm',[float(os.environ['COMMANDS'])],full,batch=6)
    if sys.argv[1]=='sensitivity':
        for pkg in sys.argv[2:]:
            for cond in ['rotor65','rotor150','sag','delay','caps']:
                if pkg=='stock' and cond.startswith('rotor'):continue
                run(pkg,'yaw_'+cond,[float(os.environ['COMMANDS'])],cohort(['rep'],[631409,631433]),cond,4)
    if sys.argv[1]=='test':
        for pkg in sys.argv[2:]:
            for cond in ['rotor65','rotor150','sag','delay','caps']:
                if pkg=='stock' and cond.startswith('rotor'):continue
                run(pkg,cond,[float(os.environ['COMMANDS'])],cohort(['rep'],[631409,631433]),cond,4)

