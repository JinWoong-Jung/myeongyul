from validate35 import *
cases['cycle']=(0,11.024,1,0,0)
def testset(c,k,cond,t,suffix,challenge=None):
    p=frozen(c)[k].copy()
    results=sim(c,[p]*len(cond),cond,t,loc=['slow']*len(cond),challenge=challenge)
    return [dict(policy=k,event=suffix,target_mps=challenge if challenge else '',**r) for r in results]
def main():
    stress=[]
    for k in ['P3','form','limit']:
        for scs in [['normal','lag4','lag8','lag28'],['grip2','vlow','mix','push_2','push4']]:
            cond=[(m,35501,l,a) for a in scs for m in range(3) for l in [0,1]]
            stress+=testset('B',k,cond,14,'stress')
        for sc,t in [('cycle',36),('lag2',120)]:
            cond=[(m,35507,l,sc) for m in range(3) for l in [0,1]]
            stress+=testset('B',k,cond,t,'restart' if t==36 else 'endurance')
            print(k,t,[(round(float(r['speed']),3),r['route'],r['reserve']) for r in stress[-6:]])
        co.write(D/'stress.csv',stress)
    challenges=[]
    for c,k in [('B','limit'),('A','limit'),('C','fast'),('D','fast'),('E','limit')]:
        for speed in [.35,.40,.45,.50]:
            cond=[(m,35513,l,'lag2') for m in range(3) for l in [0,1]]
            challenges+=testset(c,k,cond,14,'chase',speed)
        print(c,'chase finished')
        co.write(D/'challenge.csv',challenges)
    for c,k,facs in [('C','limit',[.93,.96,.98]),('D','eco',[.88,.93,.97]),('A','eco',[.82,.9,.96])]:
        cond=[(m,s,l,'lag2') for s in [35601,35603,35611] for m in range(3) for l in [0,1]]
        z=[]
        for a in facs:
            p=frozen(c)[k].copy();p[0]*=a
            rr=sim(c,[p]*len(cond),cond,20,trace=True,loc=['slow']*len(cond))
            z+=[dict(name=k+'_'+str(a),**r) for r in rr]
            print(c,a,np.mean([r['speed'] for r in rr]),sum(r['route']*r['reserve'] for r in rr))
        fields=sorted(set().union(*[r.keys() for r in z]))
        co.write(D/f'derate_{c}.csv',[{k:r.get(k,np.nan) for k in fields} for r in z])
if __name__=='__main__':main()

