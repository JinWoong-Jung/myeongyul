from stress35 import *
cfg=json.loads((F/'matched.json').read_text())
rows=[]
for tag,p,factor in [('C_low',frozen('C')['limit'],.93),('E_quarter',np.array(list(cfg['B_quarter'].values())),1.),('A_low',frozen('A')['eco'],.87)]:
    p[0]*=factor
    cond=[(m,s,l,'lag2') for s in [36101,36109,36113,36121,36133] for m in range(3) for l in [0,1]]
    vals=sim(tag[0],[p]*30,cond,20,trace=True,loc=['slow']*30)
    rows.extend(dict(name=tag,**r) for r in vals)
    print(tag,np.mean([r['speed'] for r in vals]),np.mean([r['max_sat'] for r in vals]),sum(r['route']*r['reserve'] for r in vals),sum(r['goal'] for r in vals))
keys=sorted(set().union(*(r.keys() for r in rows)))
co.write(D/'boundary_check.csv',[{k:r.get(k,np.nan) for k in keys} for r in rows])

