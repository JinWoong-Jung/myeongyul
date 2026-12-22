from stress35 import *
z=json.loads((F/'matched.json').read_text());out=[]
for tag in ['B_P3','B_quarter','B_half','B_form','B_limit']:
    cond=[(m,s,l,'cycle') for s in [35901,35909,35913,35921,35929] for m in range(3) for l in [0,1]]
    q=np.array([z[tag][k] for k in LABELS])
    rows=sim('B',[q]*30,cond,36,loc=['slow']*30,restarts=True)
    out.extend(dict(policy=tag,**r) for r in rows)
    print(tag,sum(r['stop_ok'] for r in rows),sum(r['strict'] for r in rows))
    co.write(D/'restart.csv',out)

