"""Replay six Phase 1 cases from a separate seed set for comparability only."""
from optimize import *
cases=co.rows(x.D/'yawConfirm_HP_210.csv')[:6]
cond=[(['rep','min','max'].index(c['mass']),int(c['seed']),int(c['lead'])) for c in cases]
rows=sim('D',np.tile(baseline('D'),(6,1)),cond,20)
out=[]
for c,r in zip(cases,rows):
    diff=dict(source=c['trial'])
    for k,col in [('speed','speed_m_s'),('hp','hip_pitch_sat_pct'),('impact','impact_30ms_p95_BW'),('gap_mm','min_foot_gap_mm'),('complete','complete')]:
        diff[k+'_delta']=r[k]-float(c[col])
    out.append(diff)
    print(diff)
co.write(D/'replay_delta.csv',out)
