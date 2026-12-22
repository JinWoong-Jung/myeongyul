"""Engineering tests on the locked XC pair. Same inputs applied to both modes."""
from evaluate import *
cases.update(lag2=(0,11.024,1,0,0),v108=(0,10.8,0,0,0),combined=(0,10.8,1,0,0))
rows=[]
for mode in ['robust','speed']:
    p=params('B',mode)
    for label,keys,locs,sec in [('position',['normal'],['ideal','slow','off'],20),
         ('operating',['lag2','v108','combined','lag4','push2','lowV'],['slow'],15),
         ('extended',['long'],['slow'],120)]:
        cohort=group(keys,[31601,31607,31613] if label!='extended' else [31601])
        tasks=[(cond,loc) for loc in locs for cond in cohort]
        for j in range(0,len(tasks),18):
            b=tasks[j:j+18]
            cond,loc=zip(*b)
            save={i:f'B_{mode}_{label}_{ll}' for i,((m,s,l,k),ll) in enumerate(b) if label in ('position','extended') and m==0 and l==0 and s==31601}
            rr=sim('B',[p]*len(b),cond,sec,save,trace=label!='extended',loc=loc)
            for l,r in zip(loc,rr):rows.append(dict(mode=mode,scenario_type=label,position=l,seconds=sec,**r))
        co.write(D/'feasibility.csv',rows)
        print(mode,label,len(rows),flush=True)
