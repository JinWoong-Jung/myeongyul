"""Observation timestamps and input hold matching the 2 ms substep of the retained servo."""
from simulate import *
BASE=np.array(list(load(I/'H1.json')['parameters'].values()))
def params(v):
 p=BASE.copy();p[0]=np.interp(v,[0,.05,.1,.15,.2,.25,.30,.35,.4],[0,.07,.142,.214,.287,.375,.481,.598,BASE[0]])
 return p
class Deadline:
 def __init__(self,settings,policy=None,hook=None):
    self.settings=settings;self.hook=hook;self.policy=policy
 def start(self,e,cases,pars):
    self.e=e;self.n=e.n;self.old=None;self.last=None;self.loc=[];self.held=None
    self.rng=[np.random.default_rng(int(s)*2+l+830123)for _,s,l in cases]
    def vec(k,d=0):return np.array([s.get(k,d)for s in self.settings])
    self.cmd=vec('cmd',2);self.joint=vec('joint');self.imu=vec('imu');self.extra=vec('extra');self.jitter=vec('jitter');self.drop=vec('drop');self.fix=vec('fix');self.predict=vec('predict')
    self.prior=np.zeros(self.n,bool);self.dropped=np.zeros(self.n,int)
    for x in [self.cmd,self.joint,self.imu,self.jitter]:assert (x%2==0).all()and (x>=0).all()and (x<=20).all()
    self.g=e.layout.sensor;self.i=np.arange(self.n);self.oldpos=None
    for j,k in [(2,'torque'),(3,'speed'),(4,'brake'),(5,'play'),(8,'vscale')]:
        e.par[:,j]*=vec(k,1) if j!=5 else 1
    e.par[:,5]=np.deg2rad(vec('play'))
 def measure(self,step,s):
    r=np.array([g.random(3)for g in self.rng])
    self.delta=np.round((r[:,:2]*2-1)*self.jitter[:,None]/2).astype(int)
    self.stale=r[:,2]<self.drop
    if step==0:self.stale[:]=False
    self.dropped+=self.stale
    self.e.par[:,6]=np.clip(self.cmd//2+self.delta[:,0],0,10)
    y,w,h,p,d,x=[b.copy()for b in s]
    if self.old is not None:
        ji=np.clip(self.joint//2+self.delta[:,1],0,10);im=self.imu//2
        ji[self.stale]=10
        for val,k in ((p,'q'),(d,'dq')):
            take=(ji>0)&(ji<10)
            val[take]=self.last[k][self.i[take],10-ji[take]]
            val[ji==10]=self.old[3 if k=='q'else 4][ji==10]
        mask=(im>0)&(im<10)
        if mask.any():
            data=self.last['sensor'][self.i[mask],9-im[mask]].astype(float)
            wi,xi,yi,zi=data[:,self.g['imu_quat']].T
            y[mask]=np.arctan2(2*(wi*zi+xi*yi),1-2*(yi*yi+zi*zi))
            w[mask]=data[:,self.g['gyro']]
            h[mask]=-np.stack([2*(xi*zi-wi*yi),2*(yi*zi+wi*xi),1-2*(xi*xi+yi*yi)],axis=1)
        for idx,b in enumerate([y,w,h]):b[im==10]=self.old[idx][im==10]
        sel=np.array([a.get('lag_x',False) for a in self.settings])
        x[sel]=self.old[5][sel]
        p+=self.predict[:,None]*d*ji[:,None]*.002
        h-=self.predict[:,None]*np.cross(w,h)*im[:,None]*.002
        y+=self.predict*w[:,2]*im*.002
    self.old=s
    return y,w,h,p,d,x
 def command(self,step,a):
    if self.held is not None:
        a+=np.clip(self.fix[:,None]*(a-self.prev),-.08,.08)
        a[self.stale]=self.held[self.stale]
    self.prev=a.copy();self.held=a.copy()
 def location(self,delivered,fresh):
    self.loc.insert(0,delivered.copy())
    if len(self.loc)>4:self.loc.pop()
    return np.array([(fresh[i] if k<0 else self.loc[min(k,len(self.loc)-1)][i]) for i,k in enumerate(self.extra)])
def batch(tag,configs,seeds,seconds=12,sc='std',trace_id='',file=None):
 cases=[];pp=[];args=[];keys=[];save={}
 for name,opt in configs.items():
    for seed in seeds:
        for lead in (0,1):
            if trace_id and seed==seeds[0] and lead==0:save[len(pp)]=trace_id+'_'+name
            cases.append((tag,seed,lead,opt.get('scene',sc)));pp.append(opt.get('p',BASE))
            args.append(opt);keys.append(name)
 inst=Deadline(args)
 z=sim('B',pp,cases,seconds,save or None,True,driver=inst)
 out=[dict(test=k,seconds=seconds,trace=save.get(i,''),**{('rpm_scale' if b=='speed' else b):a for b,a in opt.items()if b!='p'},lost=int(inst.dropped[i]),**{b:a for b,a in r.items()if b!='delay_ms'})for i,(k,r,opt) in enumerate(zip(keys,z,args))]
 if file:table(C/file,out)
 return out
def short(out):
 ls=[]
 for k in dict.fromkeys(z['test']for z in out):
    a=[r for r in out if r['test']==k];b=[r for r in a if int(r['complete'])]
    ls.append(dict(test=k,n=len(a),finish=len(b),passed=sum(int(r['passed'])for r in a),**{u:round(float(np.mean([float(r[u])for r in b])),5) if b else '' for u in ['actual','max_sat','hp','ap','whole_p95','lat_max','tilt_deg','yaw_end','power']}))
 return ls
def splitdelay(tag,prefix):
 plan={'nominal':{},**{'tx'+str(m):dict(cmd=m)for m in [4,6,8,10,14,20]},**{'joint'+str(m):dict(joint=m)for m in [2,4,6,10,14,20]},**{'imu'+str(m):dict(imu=m)for m in [2,4,6,10,14,20]},
 'both20':dict(joint=20,imu=20),'old28':dict(joint=20,imu=20,cmd=8,lag_x=True),'x_now':dict(extra=-1),'x_200':dict(extra=1),'x_300':dict(extra=2),'random2':dict(jitter=2),'random4':dict(jitter=4),'loss1':dict(drop=.01),'loss5':dict(drop=.05),
 'fast':dict(cmd=2,joint=2,imu=2),'bus':dict(cmd=4,joint=4,imu=2),'normal':dict(cmd=6,joint=6,imu=4),'slow':dict(cmd=8,joint=10,imu=6)}
 out=[]
 for i in range(0,len(plan),5):
    out+=batch(tag,dict(list(plan.items())[i:i+5]),[45601,53001],15)
    table(C/(prefix+'.csv'),out);table(C/(prefix+'_Summary.csv'),short(out))
    print(prefix,len(out),flush=True)
if __name__=='__main__':print('Run replay.py to evaluate the preserved settings.')
