from stress35 import *
cfg=json.loads((F/'matched.json').read_text())
def write(n,z):
    fields=sorted(set().union(*[r.keys() for r in z]))
    co.write(D/(n+'.csv'),[{k:r.get(k,np.nan) for k in fields} for r in z])
p=np.array(list(cfg['B_quarter'].values()))
cond=[(m,s,l,'lag2') for s in [35801,35809,35813,35829,35833] for m in range(3) for l in [0,1]]
results=[]
for name,q in [('E_quarter',p),('C_low',frozen('C')['limit'].copy())]:
    if name=='C_low':q[0]*=.93
    z=sim(name[0],[q]*30,cond,20,trace=True,loc=['slow']*30)
    print(name,np.mean([r['speed'] for r in z]),sum(r['route']*r['reserve'] for r in z))
    results.extend(dict(name=name,**r) for r in z)
write('extra_matched',results)
cond=[(m,s,l,'cycle') for s in [35901,35909,35913,35921,35929] for m in range(3) for l in [0,1]]
z=sim('E',[p]*30,cond,36,loc=['slow']*30,restarts=True)
print('E_quarter restart',sum(r['strict'] for r in z));write('extra_restart',z)
out=[]
for case in ['lag2','grip2','vlow','lag8','push4']:
    c=[(m,s,l,case) for m in range(3) for s in [36001,36007,36013] for l in [0,1]]
    rr=sim('E',[p]*len(c),c,15,loc=['slow']*len(c))
    out.extend(dict(policy='E_quarter',**r) for r in rr)
    print(case,sum(r['route']*r['reserve'] for r in rr),sum(r['goal'] for r in rr))
write('extra_stress',out)

