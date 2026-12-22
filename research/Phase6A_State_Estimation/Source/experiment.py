"""Phase 6A trials. Physical engine, sensor transduction and evaluator live outside the estimator."""
from common import *
from sensor_interface import VirtualSensors
from state_estimator import Body,Estimator,angles
from locomotion_controller import Feedback
from confidence_monitor import LABELS
from kinematics import mat
import argparse,itertools
settings=load(F/'experiment.json')
def rms(x):return np.sqrt(np.mean(np.square(x)))
def dangle(a):return np.arctan2(np.sin(a),np.cos(a))
class SensorEngine(Engine):
    dll='sensor_plant.dll'
    def advance(self,a,trace):
        assert a.shape==(self.n,39) and np.isfinite(a).all()
        return super().advance(a,trace)
class Trial:
    def __init__(self,section,condition,alg,cases,seconds):
        self.section=section;self.stress=condition;self.methods=alg;self.seconds=seconds
        self.options=[dict(settings['base'],**settings['profiles'][condition]) for _ in cases]
        self.spec=load(F/(cases[0][0]+'.json'))
        self.opt=self.options[0]
        self.cmd=np.array([o['command_ms'] for o in self.options])
        self.start_s=self.restart_s=.96
        self.oracles=[i for i,m in enumerate(alg) if m=='A_x']
        self.policy=None;self.hook=self.evaluate
        self.st=Estimator(Body(self.spec),alg,self.opt['predict'])
        self.fb=Feedback(alg)
        self.receiver=VirtualSensors(self.options,cases,int(seconds*50)+1)
        self.history=[];self.times=[];self.packets=[];self.evaldata=[]
        self.why=['finished']*len(cases)
        self.last=None;self.previous=None
    def engine(self,code,models,sel):
        tag=models[0][0]
        assert len(models)==1 and self.spec['xml_sha256']==sha(M/(tag+'.xml'))
        assert self.spec['actor_sha256']==sha(I/'pathB_5000k_actor.pt')
        m=model(tag)
        from inventor import verify_indices
        verify_indices(m)
        assert (m.nq,m.nv,m.nbody)==(22,21,18) and m.opt.timestep==.002
        assert [m.joint(k).name for k in [2,3]]==['gesture_L','gesture_R']
        assert m.joint('gesture_L').qposadr[0]==8 and m.joint('gesture_R').qposadr[0]==9
        if self.opt['mass_offset_kg']:
            d=state(m);i=m.body('torso').id
            install(m,d,i,add([group(m,d,i),(self.opt['mass_offset_kg'],np.array([.105,0,.34]),np.zeros((3,3)))]))
            mj.mj_setConst(m,mj.MjData(m))
        self.floors=[m.geom(k) for k in ('floor','l_sole','r_sole')]
        for a in self.floors:a.friction[0]=self.opt['mu']
        engine=SensorEngine(code,[m],sel)
        # Optional named actuator scaling on top of the B envelope, without mutating Inputs.
        custom=self.spec.get('motors',{})
        if custom:
            assert all(name in names for name in custom)
            engine.grid=engine.grid.copy();engine.hold=engine.hold.copy();engine.free=engine.free.copy()
            for name,r in custom.items():
                i=names.index(name);scale=float(r.get('torque_scale',1.));rpm=float(r.get('speed_scale',1.))
                if not .2<scale<3 or not .2<rpm<3:raise ValueError('invalid motor scale')
                engine.grid[i]=scale*np.interp(np.arange(1201)/rpm,np.arange(1201),engine.grid[i])
                engine.hold[i]*=scale;engine.free[i]*=rpm
        return engine
    def start(self,e,cases,pars):
        self.e=e;self.n=e.n
        self.lead=np.array([l for m,s,l in cases])
        o=self.opt
        e.par[:,2:4]=[o['torque_scale'],o['speed_scale']]
        e.par[:,5]=np.deg2rad(o['play_deg']);e.par[:,6]=o['command_ms']/2;e.par[:,8]=o['voltage_scale']
        self.startcom=e.f[:,82:85].copy()
        self.startroot=e.states[:,1:4].copy()
    def sample(self,step,phase,ramp):
        p=self.receiver.read(step,self.e,self.last)
        t0=time.perf_counter_ns()
        s=self.st.update(p,phase,ramp)
        self.times.append((time.perf_counter_ns()-t0)/1e3)
        self.packets.append(p)
        self.history.append(s)
        return s
    def onboard(self,step,phase,ramp):
        if self.opt['slip_mu']!=1 and step in (225,250):
            for a in self.floors:a.friction[0]=self.opt['slip_mu'] if step==225 else self.opt['mu']
        if 225<=step<230:self.e.par[:,9]=np.where(self.lead==0,1,-1)*self.opt['push_N']
        s=self.sample(step,phase,ramp)
        lateral=self.fb.update(step,s)
        # Isolated intervention for method A_x only. Other methods never receive x from the plant.
        for i in self.oracles:lateral[i]=self.e.f[i,82]-self.startcom[i,0]
        self.safe=s['status']
        self.phase=phase.copy();self.ramp=np.array(ramp,copy=True)
        return s['yaw'],s['gyro'],s['gravity'],s['pos'],s['vel'],lateral
    def command(self,step,a):
        if self.previous is not None:
            a+=np.clip(opt['fix']*(a-self.previous),-.08,.08)
            held=(self.safe==2)
            a[held]=self.previous[held]
        self.previous=a.copy()
    def record(self,step,cmd,obs,last,action):
        self.history[-1].update(cmd=cmd,obs=obs,actor=last,action=action.copy(),phase=self.phase,ramp=self.ramp)
    def evaluate(self,step,alive,fail,r,phase,kg):
        # Evaluation-only. Never pass simulator attitude, contact, x or the failure reason back to the controller.
        t=self.last
        rot=t['rot'][:,-1].reshape(-1,3,3)
        self.evaldata.append(dict(rpy=angles(rot),root=t['qpos'][:,-1,:3].copy(),pose=t['qpos'][:,-1].copy(),
            grf=t['grf'].mean(1),slip=t['slip'].max((1,2)),guard=self.e.f[:,92].copy()))
        fault=self.safe==5
        for i in np.flatnonzero(alive&fail):self.why[i]=why(self.e,i,r)
        for i in np.flatnonzero(alive&fault&~fail):self.why[i]='confidence_stop'
        fail|=fault
    def track(self,h,k,kg,start,length):
        self.h=h;self.k=k
        # At the end record the just-arrived block, without constructing another command.
        self.sample(len(self.history),self.phase,self.ramp)
        self.tlog={key:np.stack([x[key] for x in self.history if key in x]) for key in self.history[0]}
        self.truth={key:np.stack([x[key] for x in self.evaldata]) for key in self.evaldata[0]}
        self.stream={key:np.stack([getattr(p,key) for p in self.packets]) for key in vars(self.packets[0]) if key!='tick'}
    def score(self,i,row,save):
        o=self.opt;ns=round(row['duration']*50)
        row.update(method=self.methods[i],section=self.section,stress=self.stress,reason=self.why[i],
            truth_input='COM_x_50Hz' if i in self.oracles else 'none',guard='encoder_fk',command_ms=o['command_ms'],joint_ms=o['joint_ms'],imu_ms=o['imu_ms'],mu=o['mu'],
            batch=self.n,delay_ms=o['command_ms'])
        row['id']=caseid(row)
        f=self.h[:ns,i];k=self.k[:ns,i];extra(row,f,k)
        true={a:b[:ns,i] for a,b in self.truth.items()}
        pred={a:b[1:ns+1,i] for a,b in self.tlog.items() if a not in ('cmd','phase','ramp','obs','actor','action')}
        # Compare COM/pelvis translations relative to t=0. Evaluated sample at end of each 20 ms block (last substep).
        com=f[:,82:85]-self.startcom[i];root=true['root']-self.startroot[i]
        err=1000*(pred['com']-com);x=err[:,0]
        rpy=np.degrees(dangle(pred['att']-true['rpy']))
        miss=self.stream['missing'][1:ns+1,i]
        left=pred['left'];contact=true['grf']>.05*row['kg']*9.81
        single=contact[:,0]^contact[:,1]
        row.update(rmse_mm=rms(x),mae_mm=np.mean(abs(x)),p95_mm=np.percentile(abs(x),95),max_error_mm=max(abs(x)),
            forward_rmse_mm=rms(err[:,1]),forward_end_mm=-err[-1,1],pelvis_x_rmse_mm=rms(1000*(pred['pelvis']-root)[:,0]),
            com_vx_rmse_ms=rms(np.diff(x)*.05) if ns>=2 else np.nan,
            yaw_err_deg=rms(rpy[:,2]),roll_err_deg=rms(rpy[:,0]),pitch_err_deg=rms(rpy[:,1]),
            roll_rms_deg=rms(np.degrees(true['rpy'][:,0])),pitch_rms_deg=rms(np.degrees(true['rpy'][:,1])),
            drift20_mm=x[999] if ns>=1000 else np.nan,drift36_mm=x[1799] if ns>=1800 else np.nan,
            lost=int(miss.sum()),missing_rmse_mm=rms(x[miss]) if miss.any() else np.nan,
            dead_reckon_end_m=pred['imu_dead'][-1,0]-com[-1,0],slip_peak_ms=max(true['slip']),
            support_acc_pct=100*np.mean((left[single]>.5)==contact[single,0]) if single.any() else np.nan,
            double_pct=100*np.mean(pred['double']),guard_pct=100*np.mean(true['guard']>0),
            estimator_batch_us_p50=np.median(self.times[:ns]),estimator_batch_us_p95=np.percentile(self.times[:ns],95))
        for j,label in enumerate(LABELS):row['ticks_'+label]=int(sum(self.tlog['status'][:ns,i]==j))
        if ns>40:
            # Short-lag correlation on the detrended COM. Positive indicates delayed estimates.
            a,b=[v[:,0]-np.linspace(v[0,0],v[-1,0],ns) for v in (com,pred['com'])]
            row['lag_ms']=20*(np.argmax([np.corrcoef(a[5:-5],b[5+j:ns-5+j])[0,1] for j in range(-4,5)])-4)
        path=L/'traces'/(row['id']+'.npz')
        np.savez_compressed(path,com=com,est=pred['com'],dead=pred['imu_dead'],pelvis=root,root_est=pred['pelvis'],velocity=pred['velocity'],
           rpy=true['rpy'],att=pred['att'],pose=true['pose'],grf=true['grf'],slip=true['slip'],left=left,guard=true['guard'],
           status=self.tlog['status'][:ns,i],cmd=self.tlog['cmd'][:ns,i],tilt=k[:,0],missing=miss,innovation=pred['innovation'])
        if save:
            # Store sensors and independent comparison vectors in distinct files.
            np.savez_compressed(L/(row['id']+'_input.npz'),**{a:b[:ns,i] for a,b in self.stream.items()})
            np.savez_compressed(L/(row['id']+'_expected.npz'),**{a:self.tlog[a][:ns,i] for a in ('obs','actor','action','com','att','status')})
def run(section,tag,scene,targets,algs,seeds,stress='nominal',save=False,seconds=None):
    cases=[];pp=[];vv=[];labels=[]
    for v,s,l,a in itertools.product(targets,seeds,(0,1),algs):
        cases.append((tag,s,l,scene));labels.append(a);vv.append(v)
        pp.append(opt['p'] if v==.4 else params(v))
    seconds=seconds or (20 if scene=='std' else 36)
    driver=Trial(section,stress,labels,cases,seconds)
    res=sim('B',pp,cases,seconds,None,True,targets=vv,driver=driver)
    for i,r in enumerate(res):
        driver.score(i,r,save and (i==0 or len(cases)<5))
    summary(res)
    return res
def jobs(key):
    if key.startswith('N2_'):
        for sc in ('std','cycle'):
            for v in (.20,.35,.40):
                yield key,sc,[v],['D2','F3','B2','A_x'],settings['test_seeds'],'nominal'
    if key=='confirm':
        for sc in ['std','cycle']:
            for v in [.35,.40]:
                yield 'N2_W',sc,[v],['D2','F3','B2','A_x'],[62011,62027,62039,62057,62071],'nominal'
    if key=='test':
        for tag in ['N2_W','N2_X']:
            for sc in ['std','cycle']:
                for v in [.20,.35,.40]:
                    yield tag,sc,[v],['F3','D2','B2','A_x','C','E'] if tag=='N2_W' else ['F3','D2','B2','A_x'],settings['test_seeds'] if tag=='N2_W' else settings['test_seeds'][:1],'nominal'
    if key=='robust':
        for stress in settings['profiles']:
            if stress!='clean':
                yield 'N2_W','std',[.35,.40],['F3','D2'],[settings['stress_seed']],stress
    if key=='tune':
        for sc,v in [('std',[.40,.35,.20]),('cycle',[.35,.4])]:
            yield 'N2_W',sc,v,['A_x','B2','D2','F2','F3','F4','F5'],[45001 if sc=='std' else 45117],'nominal'
    if key=='screen':
        for sc,v in [('std',[.40]),('std',[.20,.35]),('cycle',[.35,.40,.20])]:
            yield 'N2_W',sc,v,['B','C','D','E','F','short'],[45001 if sc=='std' else 45117],'nominal'
    if key=='clean':
        yield 'N2_W','std',[.40],['B','C','D','E','F','short'],[45001],'clean'
def main():
    args=argparse.ArgumentParser()
    args.add_argument('suite')
    a=args.parse_args()
    out=[]
    for j in jobs(a.suite):
        out+=run(a.suite,*j,save=True)
        table(L/(a.suite+'.csv'),out)
    assert out
if __name__=='__main__':main()
