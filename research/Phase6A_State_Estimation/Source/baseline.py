"""Replay old policy with original inference batch sizes, then matched ablations."""
from common import *
class Check(Audit):
 def track(self,h,k,kg,start,length):
    self.trackdata=[(h[:n,j],k[:n,j]) for j,n in enumerate(length)]
 def start(self,*a):
    super().start(*a)
    self.hook=self.inspect
    self.why=['finished']*self.n
    self.rpy=[]
 def inspect(self,t,alive,fail,r,phase,kg):
    self.rpy.append(np.stack((np.arctan2(-r.gravity[:,1],-r.gravity[:,2]),np.arcsin(r.gravity[:,0])),1))
    for i in np.flatnonzero(alive&fail):self.why[i]=why(self.e,i,r)
def run():
 hist=[]
 orig=rows(R/'References/Walk.csv')
 for scene in ['std','cycle']:
    seed=45001 if scene=='std' else 45117
    # Same width as walk324 for the two archive checks, then fixed width 8.
    for methods,vs,models in [(['oracle']*(5 if scene=='std' else 4),[.40,.40,.40,.35,.20][:5 if scene=='std' else 4],['N2_W']),*([(['fixed']*7,[.4]*7,['N2_W'])] if scene=='std' else []),*[(list('ABCD'),[v]*4,['N2_W','N2_X']) for v in [.4,.35,.2]]]:
     for modelname in models:
        archive=len(methods[0])>1
        conditions=[];settings=[];pp=[];targets=[];labels=[]
        for j,(label,v) in enumerate(zip(methods,vs)):
            for lead in [0,1]:
                g=opt.copy()
                if label in ['fixed','B']:g['noX']=True
                p=np.array(opt['p'] if v==.4 else params(v))
                if label in ['C','D']:p[22]=0
                if label=='D':p[2]=0
                pp.append(p);settings.append(g);targets.append(v);labels.append(label)
                conditions.append((modelname,seed,lead,scene))
        a=Check(settings);a.start_s=a.restart_s=.96
        res=sim('B',pp,conditions,20 if scene=='std' else 36,None,True,targets=targets,driver=a)
        for i,(z,label) in enumerate(zip(res,labels)):
            if archive and i//2!=2:continue
            z.update(method={'A':'A','B':'fixed','C':'yaw_GT','D':'off','oracle':'A','fixed':'fixed'}[label],section='archive' if archive else 'legacy',stress='nominal',truth_input='COM+quat+guard' if label in ['oracle','A'] else 'quat+guard',joint_ms=4,imu_ms=2,command_ms=4,reason=a.why[i])
            z['id']=caseid(z)
            f,k=a.trackdata[i];extra(z,f,k)
            rpy=np.degrees(np.array(a.rpy)[:len(f),i])
            z.update(roll_rms_deg=np.mean(rpy[:,0]**2)**.5,pitch_rms_deg=np.mean(rpy[:,1]**2)**.5)
            if archive:
                r=next(r for r in orig if r['test']==scene+('_align' if label=='oracle' else '_noX') and int(r['lead'])==z['lead'])
                z.update(archived_mm=float(r['lat_max'])*1000,delta_mm=(z['lat_max']-float(r['lat_max']))*1000,archived_passed=r['passed'])
            np.savez_compressed(L/'traces'/(z['id']+'.npz'),com=f[:,82:85],tilt=k[:,0],rpy=rpy)
            hist.append(z);summary([z])
        table(L/'baseline.csv',hist)
if __name__=='__main__':run()
