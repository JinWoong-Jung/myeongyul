"""Repeat Phase 6-A validation at the original batch widths. Only F3 is counted."""
from experiment import *
from logging_io import save
a=R.parent/'Phase6A_State_Estimation'
def run_ref():
    old={r['id']:r for r in rows(a/'Experiment_Register.csv')}
    cases=[]
    for stage in ('test','confirm'):
        for tag,scene,vs,algs,seeds,stress in jobs(stage):
            if tag!='N2_W':continue
            # Companion algorithms retain the original batch dimensions.
            trial='reference'+stage
            now=run(trial,tag,scene,vs,algs,seeds,stress,save=False)
            for r in now:
                if r['method']!='F3':continue
                orig=r['id'].removeprefix('reference')
                prior=old[orig]
                err={}
                with np.load(a/prior['trace']) as m,np.load(L/'traces'/(r['id']+'.npz')) as n:
                    for k in m.files:
                        err[k]=np.max(abs(m[k].astype(float)-n[k].astype(float))) if m[k].shape==n[k].shape else float('inf')
                cases.append(dict(id=r['id'],original=orig,model='M1',scene=scene,target=vs[0],seed=r['seed'],lead=r['lead'],
                    passed=r['passed'],archived_pass=int(prior['passed']),actual=r['actual'],rmse_mm=r['rmse_mm'],duration=r['duration'],
                    reason=r['reason'],max_abs=max(err.values()),com_m=err['com'],xhat_m=err['est'],trace_fields=len(err)))
            save(C/'Phase6A_Reproduction.csv',cases)
            # The other trials are named and retained for traceability.
            save(L/(trial+'_'+scene+'_'+str(round(vs[0]*100))+'.csv'),now)
            print(trial,scene,vs,len(cases),'max_delta',max(x['max_abs'] for x in cases),flush=True)
    print('exact',sum(x['max_abs']==0 for x in cases),'/',len(cases))
if __name__=='__main__':run_ref()
