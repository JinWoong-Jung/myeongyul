from timing import *
# Unused legacy plotting import omitted.
opt=load(I/'Selected.json')
class Audit(Deadline):
 def start(self,*a):
    super().start(*a);self.hist=[];self.x0=None
 def measure(self,step,s):
    y,w,h,p,d,x=super().measure(step,s);t=step*.02
    if self.x0 is None:self.x0=x.copy()
    for i,g in enumerate(self.settings):
        if g.get('zero'):p[i]+=(np.arange(13)%2*2-1)*np.deg2rad(.5)
        if g.get('bias'):
            y[i]+=np.deg2rad(.15*t);x[i]+=.003*t
            h[i,1]+=np.deg2rad(.5);w[i]+=self.rng[i].normal(0,.01,3)
        if g.get('noX'):x[i]=self.x0[i]
    return y,w,h,p,d,x
 def location(self,delivered,fresh):
    r=super().location(delivered,fresh)
    for i,g in enumerate(self.settings):
        if g.get('noX'):r[i]=self.x0[i]
    return r
 def capture(self,step,*data):
    if getattr(self,'record',False):self.hist.append([r[0].copy()for r in data])
 def speed_profile(self,step,t):
    for i,g in enumerate(self.settings):
        if g.get('dec'):
            u=np.clip((step*.02-6.)/g['dec'],0,1)
            t[i]*=1-(1-.598/opt['p'][0])*u*u*(3-2*u)
    return t
def run():
 out=[]
 for scene,trial,seconds in [('std',['base','timed','align','s35','s20'],20),('cycle',['base','timed','align','s35'],36),('std',['zero','bias','noX','low','low35','decel','late'],20),('turn',['left','right'],12)]:
    cases=[];settings=[];pp=[];nameset=[];save={};tar=[]
    for key in trial:
        for lead in [0,1]:
            seed=45117 if scene=='cycle' else 45001
            sc=key if scene=='turn'else 'lowV' if key.startswith('low') else scene
            v=.35 if key in ('s35','low35') else .20 if key=='s20' else .40
            op={}if key=='base'else opt.copy()
            if key in ('zero','bias','noX'):op[key]=True
            if key=='late':op.update(joint=8,cmd=8,imu=4)
            if key=='decel':op.update(dec=1.35)
            if not lead and key in ('base','align','s35','s20','decel','left','right'):save[len(cases)]=scene+'_'+key
            cases.append(('N2_W',seed,lead,sc));settings.append(op);nameset.append(key)
            tar.append(v);pp.append(op.get('p',BASE) if v==.4 else params(v))
    a=Audit(settings);a.start_s=a.restart_s=np.array([.90 if k in ['base','timed'] else .96 for k in nameset])
    a.record=False
    result=sim('B',pp,cases,seconds,save,True,targets=tar,driver=a)
    for i,r in enumerate(result):
        if nameset[i]=='decel':
            r['passed']='';r['strict_band']='';r['requested']='0.40 to 0.35'
        out.append(dict(test=scene+'_'+nameset[i],ramp_s=a.start_s[i],record=save.get(i,''),**r))
    print([(z['test'],z['passed'],z['duration'],round(float(z['actual']),3)) for z in out[-len(cases):]],flush=True)
    table(C/'Walk.csv',out)
 # Replay trace for independent controller parity including phase reset, delayed packets and target generation
 for sc,t in [('std',6),('cycle',13)]:
    a=Audit([opt]);a.start_s=a.restart_s=.96;a.record=True
    z=sim('B',[opt['p']],[('N2_W',45117 if sc=='cycle' else 45001,0,sc)],t,None,True,driver=a)
    names='yaw gyro gravity pos vel x phase last ramp cmd obs actor corrected start_x ref'.split()
    np.savez_compressed(I/('replay_'+sc+'.npz'),**{k:np.stack(v[:int(round(z[0]['duration']*50))]) for k,v in zip(names,zip(*a.hist))})
if __name__=='__main__':
    raise SystemExit('Legacy helper only. Use Source/baseline.py. Frozen input traces are preserved.')
