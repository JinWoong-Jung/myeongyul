from evaluate import *
def check(c):
    tag='margin' if c=='C' else 'margin_'+c
    while not (F/(tag+'.json')).exists():time.sleep(3)
    p=np.array([json.loads((F/(tag+'.json')).read_text())['parameters'][k] for k in KEYS])
    data=[]
    for mode,values in [('margin',p),('speed',params(c,'speed'))]:
        for keys,seeds,seconds in [(['normal'],[31411,31417,31421,31427,31433],20),
                (['lag4','lag8','lag28','grip','slip','mix','lowV','push2','push'],[31441,31447],12),
                (['cycle'],[31441,31447],18),(['long'],[31441],90)]:
            allc=group(keys,seeds)
            if mode=='speed' and seconds!=20:continue
            for j in range(0,len(allc),18):
                b=allc[j:j+18]
                save={i:f'{c}_confirm_{mode}_{k}' for i,(m,s,l,k) in enumerate(b) if m==0 and l==0 and s==seeds[0] and k in ('normal','cycle','lag28','long','push')}
                rr=sim(c,[values]*len(b),b,seconds,save,seconds==20)
                for r in rr:
                    trial='_'.join(map(str,[c,mode,r['scenario'],r['mass'],r['seed'],r['lead']]))
                    data.append(dict(trial=trial,mode=mode,seconds=seconds,**r))
            co.write(D/f'confirm_{c}.csv',data)
            print(c,mode,keys[0],len(data),sum(q['goal'] for q in data),flush=True)
if __name__=='__main__':
    for c in sys.argv[1:]:
        if c=='B':
            import margin
            margin.motor='B';margin.prefix='margin_B'
            margin.tune();margin.confirm()
        check(c)
