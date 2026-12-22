"""Only simulated transducer outputs enter Packet. No base pose, contact or mass feedback."""
from dataclasses import dataclass
import numpy as np
from kinematics import rotvec
@dataclass(frozen=True)
class Packet:
    tick:int
    q:np.ndarray
    dq:np.ndarray
    gyro:np.ndarray
    accel:np.ndarray
    missing:np.ndarray
    flip:np.ndarray
    joint_age:np.ndarray
    imu_age:np.ndarray
    def validate(self):
        n=len(self.q)
        for a,shape in [(self.q,(n,15)),(self.dq,(n,13)),(self.gyro,(n,10,3)),(self.accel,(n,10,3)),
                        (self.missing,(n,)),(self.flip,(n,)),(self.joint_age,(n,)),(self.imu_age,(n,))]:
            if a.shape!=shape or not np.isfinite(a).all():raise ValueError('invalid sensor vector')
        if (self.joint_age<0).any() or (self.joint_age>.060).any() or (self.imu_age<0).any() or (self.imu_age>.010).any():raise ValueError('sensor time')
class VirtualSensors:
    def __init__(self,options,cases,steps):
        self.o=o=options
        self.n=n=len(cases)
        def vec(key):return np.asarray([x[key] for x in o])
        self.vec=vec
        # Seed tied to the trial and lead only. Draw the same samples for every method.
        rng=[np.random.default_rng(int(s)*2+lead+830123) for m,s,lead,_ in cases]
        def draw(*shape):return np.stack([r.normal(size=shape) for r in rng])
        self.bias=np.deg2rad(draw(3)*vec('gyro_bias_dps')[:,None])
        self.ab=draw(3)*vec('acc_bias_ms2')[:,None]
        self.zero=np.deg2rad(draw(15)*vec('zero_deg')[:,None])
        self.rot=rotvec(np.deg2rad(draw(3)*vec('mount_deg')[:,None]))
        self.err=draw(steps,28)
        self.imu=draw(steps,10,6)
        self.rand=np.stack([r.random((steps,2)) for r in rng])
        self.ia=vec('imu_ms')//2;self.ja=vec('joint_ms')//2
        if not (np.isin(self.ia,[1,2,3,4,5]).all() and ((self.ja>0)&(self.ja<10)).all()):raise ValueError('delay grid')
        for key in ['command_ms','joint_ms','imu_ms']:
            if (vec(key)%2).any() or np.max(vec(key))>20 or np.min(vec(key))<0:raise ValueError('delay grid')
        self.i=np.arange(n)
        self.old=np.zeros((n,10,6))
        self.held=None
    def read(self,t,eng,last):
        v=self.vec;n=self.n;i=self.i
        # Two separate timing paths follow timing.py. IMU and encoder trace are pre-integration.
        if t==0:
            q=np.column_stack((eng.states[:,1+eng.layout.qpos],eng.states[:,9:11]))
            dq=np.zeros((n,13))
            # Known stationary start on level fixture. No qbase or quaternion initialization.
            raw=self.old.copy();raw[:,:,5]=9.81
            self.old=raw
        else:
            idx=10-self.ja
            q=np.column_stack((last['q'][i,idx],last['qpos'][i,idx,8:10]))
            dq=last['dq'][i,idx]
            g=eng.layout.sensor
            a=np.concatenate([last['sensor'][:,:,g[k]] for k in ['gyro','accelerometer']],2)
            raw=np.concatenate((self.old,a),1)[i[:,None],10-self.ia[:,None]+np.arange(10)]
            self.old=a
        w=raw[:,:,:3]@self.rot+self.bias[:,None]+np.deg2rad(self.imu[:,t,:,:3]*v('gyro_std_dps')[:,None,None])
        acc=raw[:,:,3:]@self.rot+self.ab[:,None]+self.imu[:,t,:,3:]*v('acc_std_ms2')[:,None,None]
        x=q+self.zero+np.deg2rad(self.err[:,t,:15]*v('encoder_noise_deg')[:,None])
        y=dq+self.err[:,t,15:]*v('velocity_noise_rad_s')[:,None]
        counts=v('encoder_counts')[:,None]
        x=np.where(counts>0,np.round(x*counts/(2*np.pi))*2*np.pi/np.maximum(counts,1),x)
        unit=v('velocity_rpm')[:,None]*np.pi/30
        y=np.where(unit>0,np.round(y/np.maximum(unit,1e-10))*unit,y)
        lost=((self.rand[:,t,0]<v('drop'))|((t>=200)&(t<200+v('burst'))))&(t>0)
        if self.held is not None:
            x[lost]=self.held[0][lost];y[lost]=self.held[1][lost]
        self.held=(x.copy(),y.copy())
        age=np.where(t>0,v('joint_ms')+v('clock_offset_ms'),0.)*.001
        return Packet(t,x,y,w,acc,lost,self.rand[:,t,1]<v('contact_flip'),age,np.where(t>0,self.ia*.002,0.))
