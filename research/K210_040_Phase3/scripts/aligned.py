"""Longer closed-loop sequence. Recalculate moving and stopping windows separately."""
from evaluate import *
p=np.array([json.loads((F/'margin_B.json').read_text())['parameters'][k] for k in KEYS])
reset=json.loads((F/'restart_margin.json').read_text())
p=np.r_[p,reset['offset'],reset['decel'],reset['phase'],1.]
cases['lag2']=(0,11.024,1,0,0)
out=[];cycles=[]
for env,factor in [('normal',1.01),('lag2',1.025)]:
    cases['cycle']=cases[env]
    b=group(['cycle'],[32003,32009,32017,32027,32029])
    param=p.copy();param[0]*=factor
    bank=np.tile(param,(len(b),1))
    bank[:,32]=np.array([np.pi*l for m,s,l,k in b])
    names={i:f'aligned_{env}_{factor}_{m}_{s}_{l}' for i,(m,s,l,k) in enumerate(b)}
    rr=sim('B',bank,b,36,names,False,['slow']*len(b))
    for i,r in enumerate(rr):
        path=E/(names[i]+'.npz')
        with np.load(path) as a:
            com=a['com'];gr=a['grf'];sat=a['sat']
        # Retain all series for traceability.
        parts=[]
        for offset in [0,500,1000,1500]:
            if offset+300>len(com):break
            v=(com[offset+150,1]-com[offset+299,1])/2.98
            s=sat[offset+150:offset+300].mean(0).max()*100
            rest=np.linalg.norm(com[offset+499,:2]-com[offset+400,:2]) if offset+500<=len(com) else np.nan
            parts.append(dict(trial=names[i],segment=offset//500,speed=v,saturation=s,stop_drift=rest))
        cycles.extend(parts)
        good=len(parts)==4 and all(z['stop_drift']<=.03 for z in parts[:3])
        v=np.mean([k['speed'] for k in parts]) if good else np.nan
        passed=int(good and r['complete'] and r['geom'] and r['whole_p95']<=1.8 and r['lat_max']<=.1 and r['tilt_max']<=20 and r['tilt_deg']<=12)
        out.append(dict(trial=names[i],env=env,factor=factor,mass=r['mass'],lead=r['lead'],seed=r['seed'],duration=r['duration'],complete=r['complete'],geom=r['geom'],gap=r['gap_mm'],peak=r['peak'],p95=r['whole_p95'],lat_max=r['lat_max'],tilt_max=r['tilt_max'],speed=v,route_stop=passed,all_segments=int(passed and all(.39<=z['speed']<=.41 and z['saturation']<=20 for z in parts))))
    print(env,factor,sum(t['route_stop'] for t in out[-30:]),sum(t['all_segments'] for t in out[-30:]),flush=True)
co.write(R/'tables/aligned_trials.csv',out)
co.write(R/'tables/aligned_segments.csv',cycles)


