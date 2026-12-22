"""Independent checks, read-only original files. No device driver."""
from common import *
from kinematics import Body,mat
from state_estimator import Estimator
from sensor_interface import Packet
from confidence_monitor import Monitor
from inventor import verify_indices
from dataclasses import replace
from logging_io import save
from collections import Counter
import ast,platform
def check():
    import torch,scipy
    torch.set_num_threads(1)
    results=[]
    def ok(name,valid,detail):
        results.append(dict(test=name,passed=int(valid),detail=detail))
        if not valid:
            print('FAIL',name,detail);save(C/'Validation.csv',results);raise AssertionError(name)
    old=W/'Phase3C234_Integrated_System_Engineering'
    ckpt=W/'Myeongyul_Part6_3_1_K210_Gait_Stability_Optimization/checkpoints'
    files=[p for folder in [I,M] for p in folder.rglob('*') if p.is_file() and (old/p.relative_to(R)).exists()]
    paths=[dict(copy=str(p.relative_to(R)),source=str((old/p.relative_to(R)).relative_to(W)),sha256=sha(p),matches=sha(p)==sha(old/p.relative_to(R))) for p in files]
    extra=[ckpt/'pathB_5000k.pt',ckpt/'pathB_5000k_actor.jit',old/'Source/simulate.py',old/'Source/physics.cpp',old/'Source/walk324.py',old/'Source/timing.py',old/'03_Control/Deployment_Code/dry.py',old/'03_Control/Deployment_Code/faults.py',old/'Checks/Walk.csv',old/'Checks/Paired.csv']
    paths.extend(dict(copy='',source=str(p.relative_to(W)),sha256=sha(p),matches='reference') for p in extra)
    save(C/'Source_SHA256.csv',paths)
    ok('input copies',all(x['matches'] for x in paths) and len(files)>=27,len(files))
    ok('original checkpoint SHA',sha(ckpt/'pathB_5000k.pt')==cfg['checkpoint'],cfg['checkpoint'])
    src=load(S/'legacy/Deployment_Code/settings.json')
    ok('actor SHA',sha(I/'pathB_5000k_actor.pt')==src['sha256'],src['sha256'])
    ok('hardware unknown and disabled',src['mode']=='mock' and src['physical_tx']==False and all(j[k] is None for j in src['mapping'] for k in ('hardware_id','sign','zero')),'15 unmapped')
    ok('H1 configuration',Counter([j['model'] for j in src['mapping']])==dict(zip(['XL430-W250-T','XC430-W240-T','XM430-W210-T','XC330-T181-T'],[5,6,2,2])),str(cfg['packages']['B']))
    a=torch.jit.load(str(ckpt/'pathB_5000k_actor.jit'),map_location='cpu').eval()
    b=torch.jit.load(str(I/'pathB_5000k_actor.pt'),map_location='cpu').eval()
    v=b.state_dict()
    delta=[float((x-v[k.replace('net.net.','actor.net.')]).abs().max()) for k,x in a.state_dict().items()]
    ok('actor and normalization tensors',max(delta)==0 and len(delta)==len(v),f'{len(delta)} tensors / max {max(delta)}')
    with torch.inference_mode():
        for sc in ['std','cycle']:
            x=torch.tensor(np.load(I/('replay_'+sc+'.npz'))['obs'],dtype=torch.float32)
            y=a(x);err=float(abs(y-b(x)).max())
            ok('actor parity '+sc,x.shape[1]==52 and y.shape[1]==13 and err<2e-5,f'{len(x)} frames / {err:g}')
    for tag in ('N2_W','N2_X'):
        m=model(tag);verify_indices(m)
        kin=Body(load(F/(tag+'.json')));d=mj.MjData(m)
        errors=[]
        for j in range(16):
            rng=np.random.default_rng(68000+j)
            d.qpos[:]=db['start'];d.qpos[7:]+=rng.uniform(-.15,.15,15)
            d.qpos[3:7]=np.roll(Rotation.from_rotvec(rng.normal(0,.2,3)).as_quat(),1)
            d.qpos[:3]+=rng.normal(0,.2,3)
            mj.mj_forward(m,d)
            q=np.r_[d.qpos[db['q']],d.qpos[8:10]]
            feet,c,imu=kin.forward(q[None],d.site('imu').xmat.reshape(1,3,3))
            soles=np.array([d.site(s+'_sole_corner_'+str(i)).xpos for s in 'lr' for i in range(4)])
            errors.extend([np.max(abs(feet.reshape(8,3)+d.qpos[:3]-soles)),
                np.max(abs(c[0]+d.qpos[:3]-d.subtree_com[0])),np.max(abs(imu[0]+d.qpos[:3]-d.site('imu').xpos)),
                np.max(abs(kin.links[0]+d.qpos[:3]-d.xipos[1:]))])
        ok(tag+' FK feet, links, IMU, COM',max(errors)<1e-9,f'16 poses / max {max(errors):.3g} m')
    for fil in ['state_estimator','locomotion_controller','contact_estimation','confidence_monitor','kinematics','dry_run']:
        body=ast.parse((S/(fil+'.py')).read_text(encoding='utf8'))
        imports=[n.module if isinstance(n,ast.ImportFrom) else n.names[0].name for n in ast.walk(body) if isinstance(n,(ast.ImportFrom,ast.Import))]
        ok('isolated '+fil,not set(imports)&{'common','mujoco','runtime','experiment','native','serial','dynamixel_sdk','socket'},str(imports))
    p=Packet(0,np.zeros((1,15)),np.zeros((1,13)),np.zeros((1,10,3)),np.zeros((1,10,3)),np.zeros(1,bool),np.zeros(1,bool),np.zeros(1),np.zeros(1))
    s=Estimator(kin,['F3']);ph=np.zeros((1,2));ramp=np.ones(1)
    s.update(p,ph,ramp)
    for label,bad in [('duplicate tick',p),('missing time',replace(p,tick=3)),('nonfinite',replace(p,tick=1,q=p.q+np.nan)),('IMU too old',replace(p,tick=1,imu_age=np.array([.02])))]:
        failed=False
        try:s.update(bad,ph,ramp)
        except ValueError:failed=True
        ok('packet '+label,failed,'rejected')
    mon=Monitor(1)
    def step(missing=False,support=False,conflict=0.,innovation=0.):
        return int(mon.update(replace(p,missing=np.array([missing])),np.array([support]),np.array([conflict]),np.array([innovation]))[0])
    observed=[step(),step(innovation=.4),step(True),step(False,True,.01),step(False,True,.01,.31),step(True),step(True),step()]
    ok('monitor transitions',observed==[0,1,2,3,4,2,5,5],str(observed))
    df=rows(R/'Experiment_Register.csv')
    ok('register',len(df)==len({x['id'] for x in df})==808,len(df))
    ok('transition count',sum(r['section']=='transition' for r in df)==24,'24 profiles')
    for row in df:
        assert all(row['sat_pct_'+j] for j in names)
        assert row['truth_input'] and row['reason'] and row['verdict'] and row['scoring_truth']=='1'
        with np.load(R/row['trace']) as z:
            assert all(np.isfinite(z[k]).all() for k in z.files)
            assert len(z['com'])==round(float(row['duration'])*50)
            if 'est' in z.files:
                assert abs(np.max(abs(z['com'][:,0]))*1000-float(row['lat_max_mm']))<1e-3
                if row['section']!='transition':assert abs(np.mean(abs(z['com'][:,0]-z['est'][:,0]))*1000-float(row['mae_mm']))<1e-3
                assert not row['drift36_mm'] or len(z['com'])==1800
                assert row['truth_input']==('COM_x_50Hz' if row['method']=='A_x' else 'none')
    ok('all 50 Hz traces',True,'length, finiteness, sensor trials MAE + excursion, truth flags')
    df=[x for x in df if x['criterion']=='legacy']
    cmp=rows(R/'Method_Comparison.csv')
    ok('group counts',sum(int(x['n']) for x in cmp)==len(df) and sum(int(x['passed']) for x in cmp)==sum(int(x['passed']) for x in df),len(cmp))
    ok('archive parity',all(abs(float(z['delta_mm']))<.001 and z['passed']==z['archived_passed'] for z in rows(C/'Archive_Parity.csv')),'6 rows')
    for section in ['test','confirm','robust']:
        seeds={x['seed'] for x in df if x['section']==section}
        other={x['seed'] for x in df if x['section']!=section}
        ok('seed split '+section,not seeds&other,str(sorted(seeds)))
    for sc in ['std','cycle']:
        a=[x for x in df if x['model']=='N2_W' and x['method']=='F3' and x['scenario']==sc and x['section'] in ['test','confirm'] and x['requested']=='0.35']
        ok('0.35 '+sc,len(a)==16 and sum(int(x['passed']) for x in a)==16,'16/16')
    check=rows(C/'DryRun.csv')
    ok('no TX and sensor replay',len(check)==13 and all(int(x['sent'])==0 and max(float(v or 0) for k,v in x.items() if k.endswith('_max'))<2e-5 for x in check),sum(int(x['frames'])for x in check[1:]))
    ok('no legacy TX',all(r['sent']=='0' for r in rows(C/'Replay.csv')),'902 frames')
    for video in rows(C/'Videos.csv'):
        ok(video['name'],sha(R/'Walking_Videos'/video['name'])==video['sha256'] and video['decoded']=='yes',video['frames'])
    save(C/'Validation.csv',results)
    print(len(results),'checks passed')
    js(C/'Environment.json',dict(os=platform.platform(),processor=platform.processor(),python=sys.version,mujoco=mj.__version__,numpy=np.__version__,torch=str(torch.__version__),scipy=scipy.__version__,physical_tx=False))
if __name__=='__main__':check()
