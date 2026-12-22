from stress35 import *
def additional():
    trial=[];cfg=frozen('B')
    for c,k,ratios in [('D','P3',[.86,.91,.95,.975]),('B','form',[.25,.50,.75]),('B','limit',[.25,.50,.75])]:
        for a in ratios:
            if c=='D':p=cfg[k].copy();p[0]*=a
            else:p=(1-a)*cfg['P3']+a*cfg[k]
            cond=[(m,s,l,'lag2') for s in [35701,35703,35711] for m in range(3) for l in [0,1]]
            z=sim(c,[p]*18,cond,20,trace=True,loc=['slow']*18)
            trial+=[dict(name=k+'_'+str(a),**r) for r in z]
            print(c,k,a,sum(r['route']*r['reserve'] for r in z),np.mean([r['speed'] for r in z]))
            if c=='B':
                cond=[(m,35717,l,x) for x in ['lag4','vlow','grip2','push4'] for m in range(3) for l in [0,1]]
                z=sim(c,[p]*len(cond),cond,12,loc=['slow']*len(cond))
                trial+=[dict(name=k+'_'+str(a),**r) for r in z]
        fields=sorted(set().union(*[r.keys() for r in trial]))
        co.write(D/'interpolation.csv',[{k:r.get(k,np.nan) for k in fields} for r in trial])
if __name__=='__main__':additional()

