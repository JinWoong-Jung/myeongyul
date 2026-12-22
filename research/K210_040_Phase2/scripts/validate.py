"""Select on held-out development trials. Freeze configurations before test."""
from optimize import *
def get_shortlist(code):
    options=[]
    for stage in ['search','refine']:
        data=co.rows(D/f'{stage}_{code}.csv')
        pairs=[data[i:i+2] for i in range(0,len(data),2)]
        assert len(pairs)==200
        good=[p for p in pairs if all(int(r['complete']) and int(r['geom']) and np.isfinite(float(r['impact'])) for r in p)]
        def quality(pair):
            return max(float(r['score'])+max(0,float(r['impact'])-1.76)*6 for r in pair)
        def load(pair):
            return quality(pair)+.03*max(float(r['max_sat']) for r in pair)
        def quick(pair):
            return max(abs(float(r['speed'])-.4)*30+max(0,float(r['impact'])-1.8)*3 for r in pair)
        selected=[]
        for key,num in [(quality,4),(load,1),(quick,1)]:
            todo=sorted([p for p in good if p not in selected],key=key)
            selected+=todo[:num]
        for pair in selected:
            a=pair[0]
            options.append((stage+'_'+a['gen']+'_'+a['candidate'],np.array([float(a[k]) for k in PARAM])))
    return options

def validate(code):
    options=get_shortlist(code)
    cohort=[(m,VALID,l) for m in [0,1,2] for l in [0,1]]
    records=[];ranked=[]
    for j in range(0,len(options),3):
        group=options[j:j+3]
        rows=sim(code,np.repeat([p for tag,p in group],6,axis=0),cohort*len(group),12.)
        for i,(tag,p) in enumerate(group):
            rr=rows[6*i:6*i+6]
            for r in rr:records.append(dict(choice=tag,**r))
            bad=sum(1-r['complete']*r['geom'] for r in rr)
            limits=sum(1-r['safe'] for r in rr)
            speed=np.nanmean([r['speed'] for r in rr])
            score=np.mean([r['score'] for r in rr])
            max_imp=max(r['impact'] for r in rr)
            key=(bad,limits,-sum(r['pass040'] for r in rr),score+.02*max(r['max_sat'] for r in rr)+.6*max(r['lat_m'] for r in rr))
            ranked.append((key,tag,p,speed,max_imp))
    ranked.sort(key=lambda a:a[0])
    key,tag,p,speed,max_imp=ranked[0]
    print('validation',code,tag,key,speed,max_imp,flush=True)
    co.write(D/f'validation_{code}.csv',records)
    co.savejson(ROOT/'configs'/f'{code}.json',dict(code=code,pack=MOTORS[code],choice=tag,
        policy=x.label,parameters=dict(zip(PARAM,p)),train_seeds=TRAIN,validation_seed=VALID,test_seeds=TEST))
if __name__=='__main__':
    for code in sys.argv[1:]:
        while not (D/f'refine_{code}.csv').exists():time.sleep(3)
        validate(code)

