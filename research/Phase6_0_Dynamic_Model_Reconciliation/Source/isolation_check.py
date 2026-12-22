"""Replay identical sensor streams while poisoning all unused simulator-only channels."""
from common import *
from experiment import SensorEngine,VirtualSensors,Body,Estimator,Feedback,settings
from logging_io import save
import copy
def check(modelname='M3'):
    o=settings['base']
    spec=load(F/(modelname+'.json'))
    e=SensorEngine('B',[model(modelname)],[0])
    # Real substeps at home, no physical interface.
    s=copy.copy(e)
    s.states=e.states.copy();s.states[:,:8]=np.nan;s.states[:,1+e.m.nq:]=np.nan
    s.f=np.full_like(e.f,np.nan);s.sensor=np.full_like(e.sensor,np.nan)
    s.datas=None;s.models=None;s.probes=None
    alg=['F3']
    rx=[VirtualSensors([o],[(modelname,67201,0,'std')],100) for _ in range(2)]
    est=[Estimator(Body(spec),alg) for _ in range(2)]
    fb=[Feedback(alg) for _ in range(2)]
    previous=[None,None];out=[]
    for i in range(80):
        data=[]
        phase=np.array([[0.,-np.pi]])+i*2*np.pi*.02*opt['p'][1]
        for j,engine in enumerate([e,s]):
            p=rx[j].read(i,engine,previous[j])
            z=est[j].update(p,phase,np.ones(1))
            data.append(np.hstack([z[k].ravel() for k in ['gyro','gravity','yaw','pos','vel','com','left','status']]+[fb[j].update(i,z)]))
        assert np.isfinite(data).all() and np.array_equal(*data)
        out.append(dict(tick=i,max_abs=float(np.max(abs(data[0]-data[1]))),sent=0))
        orig=e.unpack(e.advance(np.column_stack((np.zeros((1,13)),home[None],np.zeros((1,13)))),True))
        fake={k:np.full_like(v,np.nan) for k,v in orig.items()}
        for k in ['q','dq']:fake[k]=orig[k]
        fake['qpos'][:,:,8:10]=orig['qpos'][:,:,8:10]
        for k in ['gyro','accelerometer']:
            sl=e.layout.sensor[k];fake['sensor'][:,:,sl]=orig['sensor'][:,:,sl]
        previous=[orig,fake]
    save(C/('Isolation_'+modelname+'.csv'),out)
    print('sensor-only parity',len(out))
if __name__=='__main__':
    for t in ['N2_X','N2_W','M2','M3','M4_heavyTop','M5_pair']:check(t)
