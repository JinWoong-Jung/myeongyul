"""Independent mechanism checks at equal seeds. No controller selection."""
from evaluate import *
for c in 'ABC':
    while not (F/f'{c}.json').exists():time.sleep(2)
    p=params(c,'speed')
    base=group(['normal'],[31501,31513])
    result=[]
    for j in range(0,6,2):
        bank=[]
        for i in [j,j+1]:
            q=p.copy()
            key=['as_is','no_position','no_startup','cmd95','cmd90','cmd85'][i]
            if i==1:q[22]=0
            if i==2:q[29]=0
            if i>=3:q[0]*=[.95,.90,.85][i-3]
            bank.append((key,q))
        rows=sim(c,np.repeat([v for k,v in bank],len(base),axis=0),base*2,20)
        result.extend(dict(probe=bank[n//len(base)][0],**r) for n,r in enumerate(rows))
    co.write(D/f'probe_{c}.csv',result)
    print(c,'ablation done')
# Replay Phase 2 with the same 6-wide batch and original jitter. Do not include in new experiments.
out=[]
for c in 'AC':
    ref=[a for a in co.rows(W/f'K210_040_Phase2/data/test_{c}.csv') if a['mode']=='after'][:6]
    rr=sim(c,[params(c,'P2')]*6,[(MASSES.index(r['mass']),int(r['seed']),int(r['lead']),'normal') for r in ref],20)
    for a,b in zip(ref,rr):
        out.append(dict(source=a['trial'],**{k:b[k]-float(a[k]) for k in ['complete','speed','impact','hp','ap','gap_mm']}))
co.write(D/'replay.csv',out)
