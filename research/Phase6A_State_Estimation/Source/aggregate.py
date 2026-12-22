"""Aggregate all experiments without treating duplicated archive checks as extra trials."""
from common import *
from collections import defaultdict,Counter
from kinematics import rotvec,mat
from logging_io import save
files=['baseline','screen','clean','tune','test','robust','confirm']
def num(a,k):
    return float(a.get(k) or 'nan')
def group(r,cols):
    d=defaultdict(list)
    for x in r:d[tuple(x[c] for c in cols)].append(x)
    return d
def stat(a,k,f=np.mean):
    vals=np.array([num(x,k) for x in a])
    return float(f(vals[np.isfinite(vals)])) if np.isfinite(vals).any() else ''
def counts(a,k):
    return int(sum(int(x[k]) for x in a if x.get(k)))
def reasons(r):
    if r['reason']!='finished':return r['reason']
    issues=[]
    if int(r['geom'])!=1:issues.append('geometry')
    if num(r,'whole_p95')>1.8:issues.append('impact_all')
    if num(r,'lat_max')>.1:issues.append('lateral')
    if num(r,'tilt_deg')>12 or num(r,'tilt_max')>20:issues.append('tilt')
    if r['scenario']=='cycle':
        if int(r['n_stop_ok'])<3:issues.append('stop_drift')
        for j in range(4):
            if abs(num(r,'v'+str(j))-num(r,'requested'))>.02:issues.append('speed'+str(j))
            if abs(num(r,'dir'+str(j)))>5:issues.append('direction'+str(j))
            if num(r,'sat'+str(j))>20:issues.append('sat'+str(j))
    else:
        if num(r,'impact')>1.8 or num(r,'landings')<20:issues.append('landing')
        if abs(num(r,'err'))>.02:issues.append('speed')
        if abs(num(r,'course'))>5:issues.append('direction')
        if num(r,'max_sat')>20:issues.append('sat')
    return '|'.join(issues) or 'pass'
def enrich(r):
    ident=r['id'];trace='Logs/traces/'+ident+'.npz'
    cols='id section method model scenario stress requested seed lead truth_input complete passed strict_band duration reason'.split()
    a={k:r[k] for k in cols}
    a.update(lat_max_mm=1000*num(r,'lat_max'),trace=trace,verdict=reasons(r),
             planned_s=36 if r['scenario']=='cycle' else 20,scoring_truth=1,transmitted=0)
    assert (a['verdict']=='pass')==bool(int(r['passed'])),(a,r)
    if a['section'] in ('archive','legacy'):
        a.update(guard='legacy_GT',lat_source='true_subtree_COM_10Hz_noisy_delayed' if r['method']=='A' else 'none')
    else:
        a['lat_source']=dict(A_x='true_subtree_COM_50Hz',B='none',B2='none').get(a['method'],'estimated')
        with np.load(R/trace,allow_pickle=False) as z:
            ns=len(z['com']);q=z['pose'].astype(float)
            assert ns==round(float(r['duration'])*50)
            e=z['est'][:,0]-z['com'][:,0]
            assert abs(1e3*np.sqrt(np.mean(e**2))-num(r,'rmse_mm'))<.0001
            spec=load(F/(r['model']+'.json'))
            v=np.zeros((ns,3));v[:,2]=q[:,7]
            pcb=np.asarray(spec['imu_xyz_m']);t=np.asarray(spec['links'][1]['origin_m'])
            world=q[:,:3]+(mat(q[:,3:7])@(t+rotvec(v)@pcb)[:,:,None])[:,:,0]
            j0=np.random.default_rng(int(r['seed'])).uniform(-.65,.65,13)[0]
            imu0=db['start'][:3]+t+rotvec(np.array([0,0,np.deg2rad(j0)]))@pcb
            naive=z['dead'][:,0]-(world[:,0]-imu0[0])
            gr=z['grf']>.05*num(r,'kg')*9.81
            single=np.flatnonzero(gr[:,0]^gr[:,1])
            a.update(first_single_support=('L' if gr[single[0],0] else 'R') if len(single) else 'none',
                dead_imu_rmse_mm=1e3*np.sqrt(np.mean(naive**2)),dead_imu_end_mm=1e3*naive[-1],
                x_end_mm=e[-1]*1e3,peak_est_abs_mm=abs(e).max()*1000,
                support_transitions=int(np.count_nonzero(np.diff(z['left']>.5))),
                lost_command_ticks=int((z['status']==2).sum())+int(r['reason']=='confidence_stop' and r['stress']=='fault'),
                time_fault_ticks=int((z['status']==5).sum()),
                n_flag_slip=int((z['status']==4).sum()),n_flag_ambiguous=int((z['status']==3).sum()),
                lateral_vel_pelvis_rmse_ms=np.sqrt(np.mean((np.diff(z['pelvis'][:,0])*50-z['velocity'][1:,0])**2)))
            if r['stress'] in ['impact','slip','fault']:
                a['reached_event']=int(ns>(200 if r['stress']=='fault' else 225))
            if r['stress'] in ['nominal','slip'] and ns>250:
                a['slip_window_p50_ms']=np.median(z['slip'][225:250])
                a['slip_window_p95_ms']=np.percentile(z['slip'][225:250],95)
            if (L/(ident+'_input.npz')).exists():a['sensor_npz']='Logs/'+ident+'_input.npz'
    a.update({k:v for k,v in r.items() if v not in ('','nan') and k not in a})
    return a
def compare(rows_,keys):
    matrix=[]
    for groupkey,grp in group(rows_,keys).items():
        complete=[x for x in grp if int(x['complete'])]
        m=dict(zip(keys,groupkey))
        m.update(n=len(grp),finished=len(complete),passed=counts(grp,'passed'),strict=counts(grp,'strict_band'),
                 pass_pct=100*counts(grp,'passed')/len(grp),n_tilt_stop=sum(x['reason']=='tilt>30deg' for x in grp),
                 n_confidence_stop=sum(x['reason']=='confidence_stop' for x in grp),
                 n_stop_windows=counts(grp,'n_stop_windows'),n_stop_ok=counts(grp,'n_stop_ok'),
                 n_restart_windows=counts(grp,'n_restart_windows'),n_restart_ok=counts(grp,'n_restart_ok'))
        for k in ['actual','err','lat_max_mm','course','tilt_max','tilt_deg','max_sat','whole_p95','rmse_mm','mae_mm','p95_mm','max_error_mm','forward_rmse_mm','forward_end_mm','com_vx_rmse_ms','yaw_err_deg','pitch_err_deg','roll_err_deg','drift20_mm','drift36_mm','dead_imu_rmse_mm','support_acc_pct','guard_pct','lag_ms','n_flag_slip']:
            m[k+'_complete_mean']=stat(complete,k)
        for k in ['lat_max_mm','rmse_mm','max_error_mm','max_sat','tilt_max','guard_pct']:
            m[k+'_complete_worst']=stat(complete,k,np.max)
        for k in ('drift20_mm','drift36_mm','course','dead_imu_end_mm','err'):
            m[k+'_complete_abs_mean']=stat(complete,k,lambda v:np.mean(abs(v)))
        m['reasons']=json.dumps(dict(Counter(x['verdict'] for x in grp)),ensure_ascii=False)
        matrix.append(m)
    return matrix
def main():
    records=[]
    for f in files:
        print(f)
        records.extend(enrich(r) for r in rows(L/(f+'.csv')))
    assert len({r['id'] for r in records})==len(records)
    for x in records:x['criterion']='legacy'
    extra_rows=[]
    for x in rows(R/'Transition_Probe.csv'):
        z=dict(x,section='transition',stress='nominal',requested=x['first']+'→'+x['second']+'→'+x['first'],
               criterion='transition_probe',passed=x['probe_passed'],scoring_truth=1,transmitted=0,planned_s=20,
               verdict=('pass' if x['probe_passed']=='1' else x['reason'] if x['reason']!='finished' else 'probe_limits'),
               command_ms=4,joint_ms=4,imu_ms=2,guard='encoder_fk',lat_source='estimated')
        extra_rows.append(z)
    save(R/'Experiment_Register.csv',records+extra_rows)
    save(R/'Method_Comparison.csv',compare(records,'section model scenario stress requested method truth_input'.split()))
    val=[r for r in records if r['section'] in ('test','confirm') and r['model']=='N2_W' and r['method'] in ('D2','F3','A_x','B2')]
    save(C/'Combined_W.csv',compare(val,'scenario requested method truth_input'.split()))
    save(C/'Failed_Trials.csv',[dict(id=x['id'],reason=x['reason'],verdict=x['verdict'],duration=x['duration'],truth_input=x['truth_input'],trace=x['trace']) for x in records+extra_rows if not int(x['passed'])])
    save(C/'Archive_Parity.csv',[{k:x.get(k,'') for k in 'id archived_mm lat_max_mm delta_mm archived_passed passed'.split()} for x in records if x['section']=='archive'])
    print(len(records),Counter(x['section'] for x in records))
if __name__=='__main__':main()
