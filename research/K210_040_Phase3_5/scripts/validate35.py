from model35 import *
MOTORS['E']='HP_XC_AP'
def finalists(c):
    out={}
    b=base(c)
    for fac in [.82,.92,1,1.06,1.12,1.2,1.3]:
        q=b.copy();q[0]*=fac;out['g'+str(round(fac*100))]=q
    for key in ([c,'Bn'] if c=='B' else [c]):
        a=co.rows(D/f'train_{key}.csv')
        pairs=[a[i:i+2] for i in range(0,len(a),2)]
        pairs=[h for h in pairs if all(int(j['complete']) and int(j['geom']) and np.isfinite(float(j['impact'])) for j in h)]
        def rank(h):
            v,s,p,i=[np.mean([float(r[k]) for r in h]) for k in ['speed','max_sat','impact','inward95']]
            return [float(h[0]['loss']),-v+max(0,p-1.77)*.15,-v+.004*max(0,s-15)+max(0,p-1.66)*.14,abs(v-.4)+.002*max(0,s-18)+.13*max(0,p-1.67)+.001*i]
        for j,n in enumerate([4,2,2,2]):
            for h in sorted(pairs,key=lambda h:rank(h)[j])[:n]:
                pairs.remove(h);r=h[0];out[key+'_'+r['gen']+'_'+r['idx']]=np.array([float(r[k]) for k in LABELS])
    return out
def frozen(c):
    # Ankle replacement is a paired transfer of the same controller.
    key='B' if c=='E' else c
    return {k:np.array([p[n] for n in LABELS]) for k,p in json.loads((F/(key+'.json')).read_text()).items()}
def dev(c):
    cfg=finalists(c)
    if c!='B':
        for k,q in frozen('B').items():cfg['transfer_'+k]=q
    cond=[(m,35301,l,'lag2') for m in range(3) for l in [0,1]]
    names=list(cfg);results=[];rows=[]
    for i in range(0,len(names),4):
        ids=names[i:i+4]
        rr=sim(c,np.repeat([cfg[a] for a in ids],6,axis=0),cond*len(ids),10,loc=['slow']*(len(ids)*6))
        for j,k in enumerate(ids):
            z=rr[j*6:j*6+6];rows.extend(dict(name=k,**r) for r in z)
            avg=lambda key:np.mean([r[key] for r in z if r['complete']] or [0])
            count=lambda key:sum(r[key] for r in z)
            results.append(dict(name=k,v=avg('speed'),sat=avg('max_sat'),impact=avg('impact'),inward=avg('inward95'),width=avg('knee_p05'),tilt=avg('tilt_deg'),lat=avg('lat_max'),r=count('route'),p=sum(r['route']*r['reserve'] for r in z),g=count('goal'),a=count('complete')))
    co.write(D/f'dev_{c}.csv',rows);co.write(D/f'rank_{c}.csv',results)
    selection={}
    def pick(label,fn):
        r=max(results,key=fn);k=r['name']
        print(c,label,k,*[round(float(r[w]),3) for w in ('v','sat','impact','r','p','g','width')])
        selection[label]=dict(zip(LABELS,cfg[k]))
        results.remove(r)
    if c=='B':
        selection['P3']=dict(zip(LABELS,base(c)));results=[r for r in results if r['name']!='g100']
        pick('form',lambda q:(q['g'],q['p'],q['r'],q['width']-.95*q['inward']-20*q['lat']-.1*q['sat']-80*abs(q['v']-.4)))
    pick('limit',lambda q:(q['p'],q['r'],q['a'],q['v']-.03*q['lat']-.0003*q['sat']))
    pick('fast',lambda q:(q['r'],q['a'],q['v']))
    pick('sprint',lambda q:(q['a'],q['v']))
    if c!='B':pick('eco',lambda q:(q['r'],q['a'],q['p'],q['v']-.0045*q['sat']))
    (F/(c+'.json')).write_text(json.dumps(selection,indent=2))
def test(c):
    cfg=frozen(c)
    cond=[(m,s,l,'lag2') for s in [35401,35409,35413] for m in range(3) for l in [0,1]]
    rows=[]
    for k,v in cfg.items():
        rr=sim(c,[v]*len(cond),cond,20,save={0:c+'_'+k},trace=True,loc=['slow']*len(cond))
        rows.extend(dict(name=k,**r) for r in rr)
        print(c,k,sum(r['route'] for r in rr),sum(r['route']*r['reserve'] for r in rr),np.mean([r['speed'] for r in rr]))
    fields=set().union(*[r.keys() for r in rows])
    co.write(D/f'test_{c}.csv',[{k:r.get(k,np.nan) for k in sorted(fields)} for r in rows])
if __name__=='__main__':
    for c in sys.argv[1:]:
        if c!='E':
            while not (D/f'train_{c}.csv').exists():time.sleep(2)
            dev(c)
        test(c)

