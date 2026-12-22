"""Causal state estimation, independent of the simulation and reward code."""
import numpy as np
from kinematics import Body,rotvec,mv,tr
from contact_estimation import Contacts
from confidence_monitor import Monitor
def angles(R):
    return np.column_stack((np.arctan2(R[:,2,1],R[:,2,2]),np.arcsin((-R[:,2,0]).clip(-1,1)),np.arctan2(R[:,1,0],R[:,0,0])))
class Estimator:
    def __init__(self,body,methods,predict=.7):
        self.body=body
        n=len(methods);self.n=n;self.tick=-1
        self.pred=predict
        self.contacts=Contacts(n);self.monitor=Monitor(n)
        self.C=np.isin(methods,['C'])
        self.imu_leg=np.isin(methods,['D2','F2','F3','F4','F5','A_x','B2'])
        self.K=np.isin(methods,['E','FK'])
        self.p=np.zeros((n,3));self.v=self.p.copy()
        self.dead=self.p.copy();self.vi=self.p.copy()
        self.var=np.full((n,2),.0001)
        self.gv=self.p.copy()
        self.prev=None
    def update(self,p,phase,ramp):
        p.validate()
        if p.tick!=self.tick+1:raise ValueError('non-sequential tick')
        self.tick=p.tick
        w=p.gyro[:,-1]
        q=p.q.copy()
        q[:,:13]+=self.pred*p.joint_age[:,None]*p.dq
        if not self.tick:
            # Direction from level launch fixture and measured waist angle. Initial heading is the reference.
            v=np.zeros_like(w);v[:,2]=q[:,0]
            self.rot=rotvec(v)@self.body.imu
            self.ref=angles(self.rot)[:,2]
        else:
            # 500 Hz body gyro, weak gated accelerometer correction. Accumulators include a deliberately naive comparator.
            dR=rotvec(p.gyro*.002)
            dv=np.zeros_like(w)
            for k in range(10):
                self.rot=self.rot@dR[:,k]
                a=mv(self.rot,p.accel[:,k])
                a[:,2]-=9.81
                self.dead+=.002*self.vi+.000002*a
                self.vi+=.002*a;dv+=.002*a
            av=p.accel.mean(1)
            norm=np.linalg.norm(av,axis=1)
            good=(abs(norm-9.81)<.35)&(np.linalg.norm(w,axis=1)<.5)
            # Use only low-dynamic samples, with limited bandwidth. No yaw from accelerometer.
            da=np.cross(av/np.maximum(norm[:,None],.01),self.rot[:,2])
            self.rot=self.rot@rotvec(.002*da*good[:,None])
        R=self.rot@rotvec(w*(self.pred*p.imu_age[:,None]))
        rpy=angles(R)
        feet,c,imu=self.body.forward(q,R)
        basic,delta,z,l,double,conflict=self.contacts.update(feet,phase,ramp,p.flip)
        if self.prev is None:
            self.prev=(c,imu)
            self.c0=c.copy()
            self.z0=z.copy()
            dv=np.zeros_like(w)
        cprev,iprev=self.prev
        self.prev=(c,imu)
        # Translational increments are expressed at the IMU, then moved to COM.
        di=imu-iprev
        zleg=50*(delta+di)
        vpred=self.gv+dv
        innov=np.linalg.norm(vpred[:,:2]-zleg[:,:2],axis=1)
        status=self.monitor.update(p,double,conflict,innov)
        # Contact-aided diagonal Kalman filter, horizontal IMU velocity only.
        P=self.var+.045**2
        sig=.024+np.minimum(.12,5*conflict)*double+.25*p.missing
        gain=P/(P+sig[:,None]**2)
        self.var=(1-gain)*P
        # If support is ambiguous, err toward the corner velocity compatible
        # with inertial propagation. Never observe true foot loads.
        candidates=50*(self.contacts.candidates+di[:,None])
        resid=np.linalg.norm(candidates-vpred[:,None],axis=2)
        ll=self.contacts.h/.0013+np.clip((resid[:,1]-resid[:,0])/.085,-5.,5.)
        mix=1/(1+np.exp(-np.clip(ll,-30,30)))
        mix=np.where(p.flip,1-mix,mix)
        llv=mix[:,None]*candidates[:,0]+(1-mix[:,None])*candidates[:,1]
        fused=.18*vpred+.82*llv
        self.gv=vpred.copy()
        self.gv[:,:2]+=gain*(zleg[:,:2]-vpred[:,:2])
        self.gv[:,2]=zleg[:,2]
        jump=np.where(self.C[:,None],basic,delta)
        jump=np.where(self.K[:,None],.02*self.gv-di,jump)
        self.gv=np.where(self.imu_leg[:,None],fused,self.gv)
        jump=np.where(self.imu_leg[:,None],.02*fused-di,jump)
        l=np.where(self.imu_leg,mix,l)
        # Missing joint packet only: IMU bridge for a single tick; repeated loss latches STOP.
        jump=np.where(p.missing[:,None],.02*vpred-di,jump)
        self.p+=jump
        self.p[:,2]=self.z0-z
        self.v=.55*self.v+.45*jump*50
        com=self.p+c-self.c0
        return dict(pos=q[:,:13],vel=p.dq,gyro=w,gravity=-R[:,2],att=rpy,yaw=rpy[:,2]-self.ref,
                    x=com[:,0],com=com,pelvis=self.p.copy(),velocity=self.v.copy(),imu_dead=self.dead.copy(),
                    left=l,double=double,conflict=conflict,innovation=innov,status=status)
