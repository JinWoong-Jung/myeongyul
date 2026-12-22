"""Replay and synthetic examples, no device driver and no actuator writes."""
from pathlib import Path
import csv,json,math,hashlib
import numpy as np
import torch
from supervisor import Monitor,Sample
R=Path(__file__).resolve().parents[3];I=R/'Inputs';D=Path(__file__).resolve().parent;OUT=R/'Checks'
cfg=json.loads((D/'settings.json').read_text(encoding='utf8'))
joint=cfg['mapping'];home=np.array([j['home_rad']for j in joint[:13]])
limits=np.array([j['model_limits'] for j in joint[:13]])
def table(name,a):
    with (OUT/name).open('w',encoding='utf-8-sig',newline='')as f:
        w=csv.DictWriter(f,fieldnames=a[0].keys());w.writeheader();w.writerows(a)
def load():
    path=I/'pathB_5000k_actor.pt'
    if hashlib.sha256(path.read_bytes()).hexdigest()!=cfg['sha256'] or cfg['mode']!='mock':raise ValueError('checkpoint or mode')
    torch.set_num_threads(1);net=torch.jit.load(str(path),map_location='cpu').eval()
    assert net.norm.mean.numel()==52
    return net
def convert(raw,mapping):
    if any(a[k] is None for a in mapping for k in ['hardware_id','sign','zero']):raise ValueError('uncalibrated')
    ids=[a['hardware_id'] for a in mapping]
    if len(set(ids))!=len(ids) or any(v not in range(253)for v in ids) or any(a['sign']not in (-1,1)for a in mapping):raise ValueError('invalid mapping')
    q=[];dq=[]
    for j,i in zip(mapping,ids):
        count,velocity=raw[i];q.append((count-j['zero'])*j['sign']*math.tau/4096)
        dq.append(j['sign']*velocity*.229*math.tau/60)
    x=np.array([q,dq],float)
    if not np.isfinite(x).all():raise ValueError('bad encoder')
    return x
def predict(q,dq,g,w,yaw,joint_ms,imu_ms):
    s=cfg['delay']['predict'];h=s*.001*imu_ms
    return q+s*.001*joint_ms*dq,g-h*np.cross(w,g),yaw+h*w[2]
class Attitude:
    """Body-frame down vector from gyro and signed specific force. Relative yaw for short mock traces."""
    def __init__(self):
        self.g=np.array([0.,0.,-1.]);self.yaw=0.;self.last=None
    def update(self,ts,w,accel):
        dt=0 if self.last is None else ts-self.last
        if self.last is not None and not 0<dt<=.010:raise ValueError('IMU age')
        if not np.isfinite(np.r_[ts,w,accel]).all():raise ValueError('IMU')
        self.last=ts;self.g-=dt*np.cross(w,self.g)
        n=np.linalg.norm(accel)
        if abs(n-9.81)<.6:
            a=1-math.exp(-dt/.5);self.g=(1-a)*self.g-a*accel/n
        self.g/=np.linalg.norm(self.g);self.yaw-=dt*np.dot(self.g,w)
        return self.g.copy(),self.yaw
class MockBus:
    def read(self,z,i):
        return {k:z[k][i] for k in ['gyro','gravity','yaw','pos','vel','x']}
    def read_imu(self,t):return t,np.zeros(3),np.array([0.,0.,9.81])
    def send(self,*a,**kw):raise PermissionError('No transmit backend')
def command(t,cycle,yaw,ref,x,x0,xy,smooth,p):
    step=t%500 if cycle else t;sec=step*.02
    ramp=min(1.,step*.02/.96);ramp=ramp*ramp*(3-2*ramp)
    if cycle:
        q=np.clip((sec-6.)/1.35,0,1)
        if t>=500:q+=1-np.clip(sec/.96,0,1)
        ramp=1-q*q*(3-2*q) if t>=500 else ramp*(1-q*q*(3-2*q))
    xy=.92*xy+.08*(x-x0);d=yaw-ref;smooth=.9*smooth+.1*math.atan2(math.sin(d),math.cos(d))
    u=np.clip((sec-1.1)/1.3,0,1)
    vx=p[0]*ramp*(1-p[29]*(1-u*u*(3-2*u)))
    wz=np.clip(-p[2]*smooth-p[22]*xy,-.32,.32)*(ramp if cycle else 1.)
    return np.array([vx,0.,wz]),ramp,xy,smooth
def obs(s,cmd,last,phase):
    h=phase if np.linalg.norm(cmd)>=.05 else np.full(2,np.pi)
    a=np.r_[s['gyro'],s['gravity'],cmd,s['pos']-home,s['vel'],last,np.cos(h),np.sin(h)]
    if a.shape!=(52,) or not np.isfinite(a).all():raise ValueError('invalid observation')
    return a.clip(-100,100)
def correct(actor,s,phase,ramp,p,prev):
    a=actor.copy();cs=np.cos(phase);sn=np.sin(phase);c2=np.cos(phase*2);s2=np.sin(phase*2)
    pos,dq=s['pos'],s['vel']
    for j,k in [(2,5),(3,8),(4,11),(5,14)]:
        ix=[j,j+6];u=p[k]+p[k+1]*cs+p[k+2]*sn
        if j==2:u+=p[21]*s['gyro'][0]*np.array([1,-1])
        if j==3:u+=-p[19]*dq[ix]+p[27]*c2+p[28]*s2
        if j==4:u+=p[17]*c2+p[25]*s2
        if j==5:u+=p[18]*s2-p[20]*dq[ix]+p[26]*c2
        a[ix]+=ramp*u
        if j in (3,5):a[ix]-=ramp*p[23 if j==3 else 24]*(a[ix]+home[ix]-pos[ix])
    a[[1,7]]+=ramp*(p[30]+p[31]*cs+p[32]*sn)
    a[[2,8]]+=ramp*(p[33]*c2-p[35]*pos[[2,8]])
    a[[6,12]]+=ramp*p[34]
    if prev is not None:a+=np.clip(cfg['delay']['fix']*(a-prev),-.08,.08)
    return a
def shadow(corrected,previous,decision):
    a=home+corrected
    if a.shape!=(13,) or not np.isfinite(a).all():raise ValueError('invalid target')
    if not decision['permit_shadow'] or decision['action']!='shadow_only':return None
    lo,hi=limits.T;delta=cfg['mock_step_rad']
    return np.clip(previous+np.clip(np.clip(a,lo,hi)-previous,-delta,delta),lo,hi)
@torch.inference_mode()
def main():
    net=load();bus=MockBus();p=np.array(cfg['delay']['p']);stats=[];log=[]
    for sc in ['std','cycle']:
        z=dict(np.load(I/('replay_'+sc+'.npz')));cycle=sc=='cycle'
        sm=Monitor()
        for j,k in enumerate(['boot','test','calibrate','accept','stand','walk']):sm.step(Sample(seq=j,manual=True),.4 if j==5 else 0,k)
        old=None;last=np.zeros(13);xy=smooth=0.;previous=home.copy();errors=[]
        for t in range(len(z['obs'])):
            if t==0 or (cycle and t%500==0):phase=np.array([0.,-np.pi])
            s=bus.read(z,t);cmd,ramp,xy,smooth=command(t,cycle,s['yaw'],z['ref'][0],s['x'],z['start_x'][0],xy,smooth,p)
            x=obs(s,cmd,last,phase);xx=torch.tensor(x,dtype=torch.float32)
            mu=net.norm.mean;sd=(net.norm.square-mu**2).clamp_min(1e-8).sqrt()
            independent=(xx-mu.float())/sd.float()
            actual=net.norm(torch.tensor(z['obs'][t],dtype=torch.float32))
            last=net(xx[None])[0].numpy().astype(float);old=correct(last,s,phase,ramp,p,old)
            # Synthetic permission check. No real IMU, DXL, fall guard or motor output.
            decision=sm.step(Sample(seq=t+6),.4);safe=shadow(old,previous,decision)
            if safe is not None:previous=safe
            err=[np.max(np.abs(v-u))for v,u in [(x,z['obs'][t]),(actual.numpy(),independent.numpy()),(last,z['actor'][t]),(old,z['corrected'][t])]]
            errors.append(err);log.append(dict(scene=sc,tick=t,obs_max=err[0],norm_max=err[1],actor_max=err[2],corrected_max=err[3],vx=cmd[0],wz=cmd[2],ramp=ramp,max_abs_goal=np.max(abs(previous)),hypothetical_permit=decision['permit_shadow'],sent=0))
            phase=(phase+math.tau*.02*p[1]+np.pi)%math.tau-np.pi
        stats.append(dict(scene=sc,frames=len(errors),**dict(zip(['obs_max','norm_max','actor_max','corrected_max'],np.max(errors,0)))))
    table('Replay.csv',log);table('Parity.csv',stats);print(stats)
    assert max(max(z[k]for k in ['obs_max','norm_max','actor_max','corrected_max'])for z in stats)<2e-5
    aa=Attitude()
    for i in range(50):a,y=aa.update(*bus.read_imu(i*.002))
    assert np.allclose(a,[0,0,-1])and y==0
    try:convert({},joint)
    except ValueError:pass
    else:raise AssertionError('unknown mapping')
    tt=convert({1:(2049,1)},[dict(hardware_id=1,sign=-1,zero=2048)])
    assert np.allclose(tt[:,0],[-math.tau/4096,-.229*math.tau/60])
    assert shadow(np.ones(13),home,dict(permit_shadow=False,action='inhibit')) is None
    try:bus.send(None)
    except PermissionError:pass
    else:raise AssertionError('unsafe transport')
    # Single integrated frame in fabricated encoder units. No hardware configuration is filled in.
    virtual=[dict(m,hardware_id=i,sign=(-1)**i,zero=2048)for i,m in enumerate(joint[:13])]
    encoder={j:(2048+round(home[j]*m['sign']*4096/math.tau),0) for j,m in enumerate(virtual)}
    q,dq=convert(encoder,virtual);w=np.array([0.,0.,.1])
    g,y=aa.update(.100,w,np.array([0.,0.,9.81]))
    q,g,y=predict(q,dq,g,w,y,4,2)
    assert np.allclose(g,[0,0,-1]) and abs(y-.00034)<1e-9 and np.max(abs(q-home))<=math.pi/4096
    phi=np.array([0.,-np.pi]);cmd,ramp,*_=command(0,False,y,0.,0.,0.,0.,0.,p)
    st=dict(gyro=w,gravity=g,pos=q,vel=dq)
    raw=net(torch.tensor(obs(st,cmd,np.zeros(13),phi)[None],dtype=torch.float32))[0].numpy().astype(float)
    ref=correct(raw,st,phi,ramp,p,None)
    m=Monitor()
    for j,k in enumerate(['boot','test','calibrate','accept','stand','walk']):
        d=m.step(Sample(seq=j,manual=True),.2 if j==5 else 0,k)
    bound=shadow(ref,home,d)
    assert np.isfinite(bound).all() and np.max(abs(bound-home))<=cfg['mock_step_rad']+1e-10
    assert shadow(ref,bound,m.step(Sample(seq=6,fresh=False),.2)) is None
    print('Mock OK, no transmit')
if __name__=='__main__':main()
