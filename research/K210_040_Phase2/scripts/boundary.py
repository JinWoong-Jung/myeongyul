"""Separate exploratory crossover and local command sweep, no reselection."""
from test_frozen import *
from analyze import aggregate,put,pd
seeds=[241171,241177,241181]
assert not set(seeds)&set(TEST+TRAIN+[VALID,241081])
out=[]
for c in 'ABCD':
    cohort=[(m,s,l) for m in range(3) for s in seeds for l in [0,1]]
    for policy,fac in [(k,1.) for k in 'ABCD']+[(c,k) for k in [.975,1.025,1.05]]:
        p=locked(policy);p[0]*=fac
        rows=sim(c,np.tile(p,(len(cohort),1)),cohort,20)
        for r in rows:out.append(dict(controller=policy,factor=fac,command=p[0],**r))
        print(c,policy,fac,sum(r['safe'] for r in rows),round(np.mean([r['speed'] for r in rows if r['complete']] or [np.nan]),4),flush=True)
    co.write(D/'boundary.csv',out)
    put(aggregate(pd.DataFrame(out),['code','controller','factor']),'boundary_summary')
