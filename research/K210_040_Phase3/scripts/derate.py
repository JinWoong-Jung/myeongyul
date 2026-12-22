"""Separate reduced-speed fallback screen. No selection on the main test set."""
from evaluate import *
cfg=json.loads((F/'recommended.json').read_text())
p=np.array([cfg['base'][k] for k in KEYS]);p[0]*=cfg['scale_2ms']
cases.update(v105=(0,10.5,1,0,0),grip2=(1,11.024,1,0,0),slip2=(2,11.024,1,0,0))
out=[]
for k in ['v105','grip2','slip2','lag8','lag28','mix']:
    cond=group([k],[32201,32207])
    for pair in [(1.,.95),(.90,.85)]:
        pp=np.tile(p,(24,1));pp[:,0]*=np.repeat(pair,12)
        for i,r in enumerate(sim('B',pp,cond*2,12,loc=['slow']*24)):
            out.append(dict(seconds=12,factor=pair[i//12],**r))
    print(k,sum(r['route']*r['reserve'] for r in out[-48:]))
co.write(D/'derate.csv',out)
