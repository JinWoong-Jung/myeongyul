from refine import *
def candidates(c):
    out={'P2':np.r_[old(c),0.]}
    for stage in ['train','refine']:
        data=co.rows(D/f'{stage}_{c}.csv')
        groups=[data[i:i+3] for i in range(0,len(data),3)]
        groups=[g for g in groups if all(int(r['complete']) and int(r['geom']) and np.isfinite(float(r['impact'])) for r in g)]
        def adj(g):
            return max(max(0,float(r['impact'])-1.75)+max(0,float(r['whole_p95'])-1.75) for r in g)
        for key,n in [(lambda g:float(g[0]['loss'])+adj(g)*4,4),(lambda g:float(g[0]['loss'])+adj(g)*8+.065*max(float(r['max_sat']) for r in g),2),(lambda g:adj(g)*6+65*abs(.4-np.mean([float(r['speed']) for r in g[:2]])),2)]:
            for g in sorted(groups,key=key)[:n]:
                groups.remove(g);r=g[0];id=stage+'_'+r['gen']+'_'+r['idx']
                out[id]=np.array([float(r.get(k,0)) for k in KEYS])
    return out
def choose(c):
    while not (D/f'refine_{c}.csv').exists():time.sleep(3)
    time.sleep(1)
    options=candidates(c)
    dev=[(m,31101,l,'normal') for m in range(3) for l in range(2)]+[(i%3,31103,i%2,k) for i,k in enumerate(['grip','lowV','lag8','mild','push2','mix','lag28','push'])]
    allrows=[];summary=[]
    ids=list(options)
    for st in range(0,len(ids),3):
        keys=ids[st:st+3]
        rows=sim(c,np.repeat([options[k] for k in keys],len(dev),axis=0),dev*len(keys),10)
        for i,k in enumerate(keys):
            rr=rows[i*len(dev):(i+1)*len(dev)]
            allrows+=[dict(name=k,**r) for r in rr]
            n=rr[:6]
            avg=lambda field:float(np.mean([r[field] for r in n if r['complete']] or [np.nan]))
            summary.append(dict(name=k,v=avg('speed'),sat=avg('max_sat'),impact=avg('impact'),lateral=avg('lat_max'),
                nominal=sum(r['route'] for r in n),secure=sum(r['safety'] for r in n),complete=sum(r['complete']*r['geom'] for r in rr),safe=sum(r['safety'] for r in rr),
                route=sum(r['route'] for r in rr),target=sum(r['route'] and .39<=r['speed']<=.41 for r in n),
                score=np.mean([score(r) for r in rr])))
    co.write(D/f'dev_{c}.csv',allrows)
    co.write(D/f'rank_{c}.csv',summary)
    pool=[r for r in summary if r['name']!='P2' and np.isfinite(r['v'])]
    def robust(r):
        return (r['nominal'],r['secure'],r['complete']+r['route']*.65+r['safe']*.35-30*abs(.4-r['v'])-.035*r['sat'],-r['score'])
    def fast(r):
        return (r['nominal'],r['secure'],r['target'],-abs(.4-r['v'])+.001*r['route']-.0002*r['sat'])
    selected=max(pool,key=robust);speed=max(pool,key=fast)
    print(c,selected,speed,flush=True)
    cfg={tag:{'id':v['name'],'parameters':dict(zip(KEYS,options[v['name']]))} for tag,v in [('robust',selected),('speed',speed)]}
    co.savejson(F/f'{c}.json',cfg)
def params(c,mode):
    if mode=='P2':return np.r_[old(c),0.]
    return np.array([json.loads((F/f'{c}.json').read_text())[mode]['parameters'][k] for k in KEYS])
if __name__=='__main__':
    for c in sys.argv[1:]:choose(c)
