"""Read sensor packets only; never import the simulator or any motor driver."""
from pathlib import Path
import sys,os,json,time,argparse,math
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
S=Path(__file__).resolve().parent;R=S.parent
sys.path.insert(0,str(S/'legacy/Deployment_Code'))
if (R.parent/'p60scratch/packages').is_dir() and sys.platform=='win32':sys.path.insert(0,str(R.parent/'p60scratch/packages'))
import numpy as np, torch
import dry
from state_estimator import Estimator,Body
from sensor_interface import Packet
from locomotion_controller import Feedback
from logging_io import save
from confidence_monitor import LABELS
def load(path):return json.loads(path.read_text(encoding='utf8'))
def params(v):
    p=np.array(load(R/'Inputs/Selected.json')['p'] if v==40 else list(load(R/'Inputs/H1.json')['parameters'].values()))
    p[0]={20:.287,35:.598,40:p[0]}[v]
    return p
def feed(data):
    fields=set(Packet.__annotations__)-{'tick'}
    if set(data)!=fields:raise ValueError('sensor keys')
    size=len(data['q'])
    if not all(len(v)==size for v in data.values()) or size==0:raise ValueError('truncated input')
    for t in range(size):
        yield Packet(t,**{k:v[t:t+1] for k,v in data.items()})
def simulate_stand(n=100):
    return dict(q=np.tile(np.r_[dry.home,0.,0.],(n,1)),dq=np.zeros((n,13)),gyro=np.zeros((n,10,3)),
                accel=np.tile([0.,0.,9.81],(n,10,1)),missing=np.zeros(n,bool),flip=np.zeros(n,bool),
                joint_age=np.full(n,.004),imu_age=np.full(n,.002))
@torch.inference_mode()
def replay(net,stream,method='D2',speed=35,tag='N2_W',cycle=False,lead=0,stand=False):
    if method not in ('D2','F3','C','E','B2') or dry.cfg['physical_tx'] is not False:raise ValueError('unknown method or mode')
    spec=load(R/'Configs'/(tag+'.json'))
    estimator=Estimator(Body(spec),[method])
    fb=Feedback([method])
    p=params(speed);last=np.zeros(13);old=None;xy=smooth=0.
    if stand:p[0]=0
    output=[];rows=[]
    for pkt in feed(stream):
        start=time.perf_counter_ns()
        t=pkt.tick
        if t==0 or cycle and t%500==0:
            phase=np.array([0.,-np.pi]) if t or not lead else np.array([-np.pi,0.])
        _,ramp,_,_=dry.command(t,cycle,0,0,0,0,0,0,p)
        if stand:ramp=0.
        t0=time.perf_counter_ns()
        state=estimator.update(pkt,phase[None],np.array([ramp]))
        dt=(time.perf_counter_ns()-t0)*1e-3
        status=int(state['status'][0]);lat=float(fb.update(t,state)[0])
        s={k:a[0] for k,a in state.items()}
        cmd,_,xy,smooth=dry.command(t,cycle,s['yaw'],0,lat,0,xy,smooth,p)
        if stand:cmd[:]=0.
        x=dry.obs(s,cmd,last,phase)
        last=net(torch.tensor(x,dtype=torch.float32)[None])[0].numpy().astype(float)
        candidate=dry.correct(last,s,phase,ramp,p,old)
        if old is None or status!=2:old=candidate
        if not np.isfinite(old).all():raise ValueError('nonfinite output')
        # Record the pre-guard residual. No ports, no send call and no permission for hardware.
        output.append(dict(obs=x,actor=last,action=old,com=s['com'],att=s['att'],status=status))
        rows.append(dict(tick=t,ms=20*t,estimate_us=dt,pipeline_us=(time.perf_counter_ns()-start)*1e-3,com_x_mm=s['x']*1000,
                         yaw_deg=np.rad2deg(s['yaw']),wz=cmd[2],state=LABELS[status],sent=0))
        if status==5:break
        phase=(phase+math.tau*.02*p[1]+np.pi)%(2*np.pi)-np.pi
    return {k:np.stack([x[k] for x in output]) for k in output[0]},rows
def parse_id(name):
    left,tail=name.split('_N2_')
    tag,sc,stress,seed,lead,speed=tail.split('_')
    return dict(method=left.split('_',1)[1],tag='N2_'+tag,cycle=sc=='cycle',speed=int(speed),lead=int(lead))
def run(case,net):
    if case=='stand':inp=simulate_stand();opt=dict(stand=True)
    else:
        opt=parse_id(case)
        with np.load(R/'Logs'/(case+'_input.npz'),allow_pickle=False) as f:inp=dict(f)
    actual,rows=replay(net,inp,**opt)
    errs={}
    if case!='stand':
        # Separate post-hoc check. No expected array is available during replay.
        with np.load(R/'Logs'/(case+'_expected.npz'),allow_pickle=False) as expected:
            for k,z in actual.items():
                assert z.shape==expected[k].shape
                errs[k+'_max']=float(np.max(abs(z-expected[k])))
    save(R/'Checks'/('dry_'+case+'.csv'),rows)
    q=dict(id=case,frames=len(rows),sent=sum(r['sent'] for r in rows),**errs)
    for k in ('estimate_us','pipeline_us'):
        for p in [50,95,99]:q[k+'_p'+str(p)]=round(np.percentile([r[k] for r in rows[10:]],p),2)
    print(q)
    return q
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--case',default='stand',help='stand | suite | a case ID from Logs with _input.npz')
    key=parser.parse_args().case
    ids=['stand']+sorted(p.name[:-10] for p in (R/'Logs').glob('*_input.npz') if p.name.startswith(('test_F3_N2_W','confirm_D2','robust_F3_N2_W_std_fault','robust_F3_N2_W_std_drop'))) if key=='suite' else [key]
    net=dry.load()
    assert 'mujoco' not in sys.modules
    records=[run(i,net) for i in ids]
    if key=='suite':save(R/'Checks/DryRun.csv',records)
    assert all(r['sent']==0 and max([v for k,v in r.items() if k.endswith('_max')]+[0])<2e-5 for r in records)
