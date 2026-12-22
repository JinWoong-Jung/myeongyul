"""XC margin policy, separate stop profile trials and held-out feasibility envelope."""
from evaluate import *
p=np.array([json.loads((F/'margin_B.json').read_text())['parameters'][k] for k in KEYS])
variants=[np.r_[p,offset,dur,angle] for offset,dur in [(0,.9),(.16,.9),(0,1.35),(.16,1.35)] for angle in [0.,np.pi,np.pi/2,-np.pi/2]]
base=group(['cycle'],[31801])
scores=[];dev=[]
for j in range(0,len(variants),4):
    rows=sim('B',np.repeat(variants[j:j+4],6,axis=0),base*4,16,loc=['slow']*24)
    for i in range(4):
        tt=rows[i*6:i*6+6]
        dev.extend(dict(option=i+j,**r) for r in tt)
        scores.append((sum(r['safety'] for r in tt),sum(r['route'] for r in tt),-max(r['lat_max'] for r in tt),i+j))
co.write(D/'final_dev.csv',dev)
winner=max(scores)[-1]
q=variants[winner]
print('reset',max(scores))
co.savejson(F/'restart_margin.json',dict(option=winner,offset=q[30],decel=q[31],phase=q[32]))
cases.update(lag2=(0,11.024,1,0,0),combined=(0,10.8,1,0,0))
test=[]
for key,env,seconds,ss in [('cycle',['cycle'],18,[31811,31817,31823,31831,31837]),('slow',['normal','lag2','combined','push2','grip','lowV'],15,[31841,31843,31847]),('off',['normal'],15,[31841,31843,31847]),('extended',['long'],120,[31853])]:
    for label in (['base','reset'] if key=='cycle' else [key]):
        b=group(env,ss)
        for j in range(0,len(b),18):
            bb=b[j:j+18]
            val=q if label=='reset' else p
            save={i:'B_margin_'+label+'_'+k for i,(m,s,l,k) in enumerate(bb) if m==0 and l==0 and s==ss[0] and k in ('normal','long','cycle')}
            rr=sim('B',[val]*len(bb),bb,seconds,save,trace=seconds<20,loc=['off' if label=='off' else 'slow']*len(bb))
            test.extend(dict(option=label,seconds=seconds,**r) for r in rr)
        co.write(D/'final_test.csv',test)
        print(label,len(test),sum(r['route'] for r in test),flush=True)
