"""Independent force balance, envelope replay and abridged 500 Hz evidence."""
from experiment import *
traces=OUT/'evidence'
traces.mkdir(exist_ok=True)
checks=[]
def audit(e,h,c,mode,detect,alive):
    assert alive
    pkg=c['variant']
    case=c['trial']
    code=mod.motors(pkg)
    q,v,r,a,low,high=(h[k].astype('float64') for k in ['q','dq','raw','applied','lower','upper'])
    t=np.arange(len(q))*.002
    sl=t>=3
    f=h['grf'].sum(1)/(9.81*c['kg'])
    assert abs(f[sl].mean()-1)<.02
    assert np.max(abs(np.clip(r,low,high)-a))<1.e-5
    assert h['transmission_error'].max()<1.e-6
    for k in [3,9,4,10,5,11]:
        x=np.loadtxt(S/'evidence'/('nt_'+code[k]+'.csv'),delimiter=',',skiprows=1)[::-1]*11.024/12
        rpm=abs(v[:,k])*30/np.pi
        assert np.all(np.diff(x[:,1])>=0)
        within=sl&(rpm>x[0,1])&(rpm<x[-1,1])&(rpm>.229)
        expected=np.interp(rpm[within],x[:,1],x[:,0])
        actual=np.where(v[:,k]>0,high[:,k],-low[:,k])[within]
        checks.append(dict(trial=case,joint=names[k],sku=code[k],mass_kg=c['kg'],mean_Fz_BW=f[sl].mean(),
          max_tx_error_Nm=h['transmission_error'].max(),in_digitized_rpm_pct=100*within.sum()/sl.sum(),
          peak_interpolation_error_Nm=abs(expected-actual).max(),max_clip_error_Nm=abs(np.clip(r,low,high)-a).max()))
    np.savez_compressed(traces/(case+'.npz'),t_s=t,names=np.array(names),motor=np.array(code),
        **{k:h[k] for k in ['q','dq','raw','applied','lower','upper','target','grf','com','gap','hit']})
    return stats(e,h,c,mode,detect,alive)
ro.metrics=audit
for pkg in ['stock','HP_XC','HP_350','HP_210']:
    u=mapping[-1] if pkg=='stock' else 2*mapping[-1]
    group='repro' if pkg=='stock' else 'yawConfirm'
    # Reuse the original batch shape to preserve CPU inference rounding.
    cases=cohort(['rep'],seeds)[:3 if pkg=='stock' else 6]
    ro.plant=lambda mass,cond,seed:make(pkg,mass,cond)
    eng.envelope=lambda _:mod.envelope(pkg)
    ro.observation=eng.observation if pkg=='stock' else heading_feedback()
    ref=co.rows(D/(group+'_'+pkg+'.csv'))
    cs=[ro.case(goal=.2 if pkg=='stock' else .4,internal=u,seed=s,lead=l,mass=m,variant=pkg,trial=ref[i]['trial']) for i,(m,s,l) in enumerate(cases)]
    def first(e,h,c,mode,detect,alive):
        if c['trial']==ref[0]['trial']:
            return audit(e,h,c,mode,detect,alive)
        return stats(e,h,c,mode,detect,alive)
    import experiment
    experiment.joints=[]
    ro.metrics=first
    rows=ro.runs_one(label,cs,mapping,'holdout_audit',True)
    for trial,previous in zip(rows,ref):
        assert abs(float(previous['speed_m_s'])-trial['speed_m_s'])<1e-6
        assert abs(float(previous['impact_30ms_p95_BW'])-trial['impact_30ms_p95_BW'])<1e-4
    print(pkg,checks[-1],flush=True)
co.write(traces/'physics_checks.csv',checks)

