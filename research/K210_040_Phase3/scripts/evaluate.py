from choose import *
TEST=[31201,31207,31219,31223,31231]
STRESS=[31241,31247]
def group(keys,seeds):
    return [(m,s,l,k) for k in keys for m in range(3) for s in seeds for l in [0,1]]
def run(c):
    while not (F/f'{c}.json').exists():time.sleep(2)
    time.sleep(.5)
    p=params(c,'robust')
    rows=[]
    def evaluate(tag,values,cohort,duration,full):
        part=[]
        for start in range(0,len(cohort),18):
            cond=cohort[start:start+18]
            save={i:f'{c}_{tag}_{k}' for i,(m,s,l,k) in enumerate(cond) if m==0 and s in (TEST[0],STRESS[0]) and l==0 and k in ('normal','cycle','long','push','lag28')}
            rr=sim(c,[values]*len(cond),cond,duration,save,full)
            for r in rr:
                trial='_'.join(map(str,[c,tag,r['scenario'],r['mass'],r['seed'],r['lead']]))
                part.append(dict(trial=trial,mode=tag,seconds=duration,**r))
        rows.extend(part)
        print(c,tag,cohort[0][-1],len(part),[sum(r[k] for r in part) for k in ('complete','safety','route','goal')],np.mean([r['speed'] for r in part if r['complete']] or [np.nan]),flush=True)
        co.write(D/f'test_{c}.csv',rows)
    for mode in ['robust','P2','speed']:
        if mode=='speed' and np.array_equal(p,params(c,'speed')):continue
        evaluate(mode,params(c,mode),group(['normal'],TEST),20,True)
    for keys in [['lowV','grip','lag8'],['lag28','push2','push'],['mix','slip','lag4']]:
        evaluate('robust',p,group(keys,STRESS),12,False)
    evaluate('robust',p,group(['cycle'],STRESS),18,False)
    evaluate('robust',p,group(['long'],STRESS[:1]),90,False)
    print(c,'done',flush=True)
if __name__=='__main__':
    for c in sys.argv[1:]:run(c)
