from stress35 import *
p=frozen('B');d=frozen('D');q=p['P3'].copy();q[0]*=.91
c350=frozen('C')['limit'].copy();c350[0]*=.96
options={'A_stock':frozen('A')['limit'],'C_350':c350,'D_210':q,'B_P3':p['P3'],'B_form':p['form'],'B_limit':p['limit'],'B_quarter':p['P3']*.75+p['form']*.25,'B_half':(p['P3']+p['form'])/2,'E_AP':p['P3']}
(F/'matched.json').write_text(json.dumps({k:dict(zip(LABELS,v)) for k,v in options.items()},indent=2))
def write(n,rr):
    fields=sorted(set().union(*[r.keys() for r in rr]))
    co.write(D/(n+'.csv'),[{k:r.get(k,np.nan) for k in fields} for r in rr])
rows=[];stress=[]
for k,v in options.items():
    cond=[(m,s,l,'lag2') for s in [35801,35809,35813,35829,35833] for m in range(3) for l in [0,1]]
    z=sim(k[0],[v]*30,cond,20,save={0:'final_'+k},trace=True,loc=['slow']*30)
    rows.extend(dict(name=k,**r) for r in z)
    print(k,sum(r['route']*r['reserve'] for r in z),sum(r['goal'] for r in z))
    write('matched',rows)
for k in ['B_quarter','B_half']:
    for group,t in [(['normal','lag4','lag8','lag28'],14),(['grip2','vlow','mix','push_2','push4'],14),(['cycle'],36),(['lag2'],120)]:
        cond=[(m,35501 if t==14 else 35507,l,x) for x in group for m in range(3) for l in [0,1]]
        z=sim('B',[options[k]]*len(cond),cond,t,loc=['slow']*len(cond))
        stress.extend(dict(policy=k[2:],event={14:'stress',36:'restart',120:'endurance'}[t],target_mps='',**r) for r in z)
        print(k,t,sum(r['route']*r['reserve'] for r in z))
    write('stress2',stress)

