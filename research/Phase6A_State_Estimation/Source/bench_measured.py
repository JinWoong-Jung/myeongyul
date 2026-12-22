"""Common-stream estimator comparison including an encoder-only, flat stance control."""
from common import *
from kinematics import Body,rotvec,tr,mat
from sensor_interface import Packet
from state_estimator import Estimator
from contact_estimation import Contacts
class Flat:
    def __init__(self,body):
        self.body=body
        self.last=None;self.R=np.eye(3)[None];self.contacts=Contacts(1)
        self.p=np.zeros((1,3))
    def step(self,p,phase,ramp):
        q=p.q.copy()
        q[:,:13]+=.7*p.joint_age[:,None]*p.dq
        rot=self.R@rotvec(self.body.axes[0]*q[:,0,None])@self.body.imu
        feet,c,_=self.body.forward(q,rot)
        if self.last is None:
            self.c0=c;self.last=self.body.foot_rotation
        else:
            k=int(np.argmin(feet[0,:,:,2].min(1)))
            raw=self.last[:,k]@tr(self.body.foot_rotation[:,k])@self.R
            # Products of approximate orthogonal matrices must stay on SO(3).
            u,_,vt=np.linalg.svd(raw)
            self.R=u@vt
            assert np.linalg.det(self.R[0])>.99999
            rot=self.R@rotvec(self.body.axes[0]*q[:,0,None])@self.body.imu
            feet,c,_=self.body.forward(q,rot)
            self.last=self.body.foot_rotation
        _,delta,*_=self.contacts.update(feet,phase,ramp,p.flip)
        self.p+=delta
        return self.p+c-self.c0
def compare():
    out=[]
    for f in sorted(L.glob('*_N2_W_*nominal*_input.npz')):
        if not f.name.startswith(('test_F3','confirm_D2')):continue
        key=f.name[:-10];parts=key.split('_')
        iscycle='_cycle_' in key
        with np.load(f) as data:stream=dict(data)
        with np.load(L/'traces'/(key+'.npz')) as data:target=dict(data)
        n=len(stream['q']);v=float(parts[-1])*.01
        methods=['flat','C','D','E','D2']
        spec=load(F/'N2_W.json')
        for typ in methods:
            obj=Flat(Body(spec)) if typ=='flat' else Estimator(Body(spec),[typ])
            est=[];duration=[]
            for j in range(n):
                p=Packet(j,**{k:a[j:j+1] for k,a in stream.items()})
                s=j%500 if iscycle else j
                phase=(np.array([[0.,-np.pi]])+2*np.pi*.02*opt['p'][1]*s+np.pi)%(2*np.pi)-np.pi
                u=np.clip(s*.02/.96,0,1);w=np.clip((s*.02-6.)/1.35,0,1) if iscycle else 0
                ramp=np.array([u*u*(3-2*u)*(1-w*w*(3-2*w))])
                tick=time.perf_counter_ns()
                result=obj.step(p,phase,ramp) if typ=='flat' else obj.update(p,phase,ramp)['com']
                duration.append((time.perf_counter_ns()-tick)*1e-3)
                est.append(result[0])
            e=(np.array(est[1:])-target['com'][:n-1])*1000
            assert np.isfinite(e).all()
            out.append(dict(id=key,method=typ,stream=parts[1],speed=round(v,2),scene=parts[4],seconds=(n-1)*.02,
                rmse_x_mm=np.sqrt(np.mean(e[:,0]**2)),rmse_forward_mm=np.sqrt(np.mean(e[:,1]**2)),
                end_x_mm=e[-1,0],end_forward_mm=-e[-1,1],p50_us=np.median(duration[10:]),p95_us=np.percentile(duration[10:],95)))
        table(C/'Common_Stream.csv',out)
        print(key,[(z['method'],round(z['rmse_x_mm'],1),round(z['rmse_forward_mm'],1)) for z in out[-5:]])
if __name__=='__main__':compare()
