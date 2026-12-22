"""Additional changing-command probe, evaluated apart from constant-speed runs."""
from experiment import *
from logging_io import save
class Change(Trial):
    def speed_profile(self,step,target):
        def s(t):
            u=np.clip((step*.02-t)/1.35,0.,1.)
            return u*u*(3-2*u)
        return target+(self.slow-self.fast)*(s(6)-s(13))
def run_probe(v1,v2):
    cases=[];params_list=[];algs=[]
    for s,l,alg in itertools.product([63113,63127,63139],[0,1],['F3','D2']):
        cases.append(('N2_W',s,l,'std'));algs.append(alg)
        params_list.append(opt['p'] if v1==.4 else params(v1))
    driver=Change('transition','nominal',algs,cases,20)
    driver.fast=params_list[0][0];driver.slow=params(v2)[0]
    z=sim('B',params_list,cases,20,None,True,targets=[v1]*len(cases),driver=driver)
    out=[]
    for i,r in enumerate(z):
        driver.score(i,r,False)
        f=driver.h[:round(r['duration']*50),i]
        data=dict(id=r['id'],model=r['model'],method=r['method'],seed=r['seed'],lead=r['lead'],scenario='change',first=v1,second=v2,
            truth_input=r['truth_input'],duration=r['duration'],reason=r['reason'],complete=r['complete'],lat_max_mm=r['lat_max']*1000,
            tilt_max=r['tilt_max'],tilt_rms=r['tilt_deg'],gap_mm=r['gap_mm'],max_sat=r['max_sat'],whole_p95=r['whole_p95'],rmse_mm=r['rmse_mm'],
            trace='Logs/traces/'+r['id']+'.npz',guard_pct=r['guard_pct'],reached_6s=int(len(f)>300),reached_13s=int(len(f)>650))
        ok=bool(r['route'] and r['reserve'])
        for j,(a,b,v) in enumerate([(150,299,v1),(450,599,v2),(800,949,v1)]):
            if len(f)>b:
                vel=(f[a,83]-f[b,83])/((b-a)*.02)
                ang=course(f[a:b+1,82:85])
                data['v'+str(j)]=vel;data['direction'+str(j)]=ang
                ok=ok and abs(vel-v)<=.02 and abs(ang)<=5
            else:ok=False
        data['probe_passed']=int(ok)
        data.update({k:v for k,v in r.items() if k.startswith('sat_pct_')})
        out.append(data)
    return out
if __name__=='__main__':
    data=run_probe(.35,.20)+run_probe(.40,.35)
    save(R/'Transition_Probe.csv',data)
    for m in ['F3','D2']:
        for v in [.35,.40]:
            x=[r for r in data if r['method']==m and r['first']==v]
            print(m,v,'completed / pass',sum(int(d['complete']) for d in x),sum(d['probe_passed'] for d in x))
