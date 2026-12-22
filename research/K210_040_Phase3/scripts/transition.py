"""Develop a phase reset at rest. Lock before the new restart trials."""
from evaluate import *
for mode in ['robust','speed']:
    cfg=params('B',mode)
    variants=[np.r_[cfg,offset,dur,angle] for offset,dur in [(0,.9),(.16,.9),(0,1.35),(.16,1.35)] for angle in [0,np.pi]]
    base=group(['cycle'],[31711])
    scores=[];dev=[]
    for j in range(0,8,4):
        rows=sim('B',np.repeat(variants[j:j+4],6,axis=0),base*4,16)
        for i in range(4):
            tt=rows[i*6:i*6+6]
            dev.extend(dict(option=i+j,**r) for r in tt)
            scores.append((sum(r['safety'] for r in tt),sum(r['route'] for r in tt),-max(r['lat_max'] for r in tt),i+j))
    co.write(D/f'transition_dev_{mode}.csv',dev)
    winner=max(scores)[-1]
    p=variants[winner]
    print(mode,scores,flush=True)
    co.savejson(F/f'restart_{mode}.json',dict(option=winner,offset=p[30],decel=p[31],phase=p[32]))
    test=[]
    for label in ['base','reset']:
        cohort=group(['cycle'],[31723,31727,31733])
        q=p if label=='reset' else cfg
        out=sim('B',[q]*18,cohort,18,{0:f'B_{mode}_{label}_restart'})
        test.extend(dict(option=label,**r) for r in out)
    co.write(D/f'transition_test_{mode}.csv',test)
