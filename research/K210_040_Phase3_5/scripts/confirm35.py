from stress35 import *
z=json.loads((F/'matched.json').read_text())
cases.update(medV=(0,10.8,1,0,0),vf=(0,10.8,2,0,0),lag12=(0,11.024,6,0,0))
rows=[]
for key in ['B_P3','B_quarter','B_limit']:
    p=np.array([z[key][k] for k in LABELS])
    for case in ['lag2','grip2','vlow','medV','vf','lag8','lag28','push4','mix']:
        c=[(m,s,l,case) for m in range(3) for s in [36001,36007,36013] for l in [0,1]]
        rr=sim('B',[p]*len(c),c,15,loc=['slow']*len(c))
        rows.extend(dict(policy=key,**r) for r in rr)
        print(key,case,sum(r['route']*r['reserve'] for r in rr),sum(r['goal'] for r in rr))
    co.write(D/'confirm.csv',rows)

