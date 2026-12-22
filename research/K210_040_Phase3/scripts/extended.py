from evaluate import *
def stress(c,mode):
    p=params(c,mode)
    if np.array_equal(p,params(c,'robust')):return
    out=[]
    for keys,seconds,ss in [(['lowV','grip','lag8','lag28','push2','push','mix','slip','lag4'],12,STRESS),(['cycle'],18,STRESS),(['long'],90,STRESS[:1])]:
        cond=group(keys,ss)
        for j in range(0,len(cond),18):
            b=cond[j:j+18]
            save={i:f'{c}_{mode}_{k}' for i,(m,s,l,k) in enumerate(b) if m==0 and s==STRESS[0] and l==0 and k in ('cycle','long','push','lag28')}
            for r in sim(c,[p]*len(b),b,seconds,save):
                trial='_'.join(map(str,[c,mode,r['scenario'],r['mass'],r['seed'],r['lead']]))
                out.append(dict(trial=trial,mode=mode,seconds=seconds,**r))
        co.write(D/f'extra_{c}.csv',out)
        print(c,mode,keys[0],len(out),sum(r['route'] for r in out),flush=True)
if __name__=='__main__':
    for c in sys.argv[1:]:
        if c in 'BD':
            optimize(c);refine(c);choose(c);run(c)
        stress(c,'speed')
