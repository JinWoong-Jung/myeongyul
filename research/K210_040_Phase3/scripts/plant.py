"""Phase 3 experiments, derived from the Phase 2 engine wrapper, matched before intervention."""
from pathlib import Path
import sys,copy,functools,json,os,time
R=Path(__file__).resolve().parents[1];W=R.parent
sys.path.insert(0,str(W/'K210_040_Phase2/scripts'))
from test_frozen import locked
from optimize import np,eng,mj,x,ro,met,co,mod,PARAM,MOTORS,scale
D=R/'data';F=R/'configs';E=R/'evidence'
for path in (D,F,E):path.mkdir(exist_ok=True)
NAMES=PARAM+['position_gain','hip_relief','ankle_relief','knee_sin2','ankle_cos2','swing_hip_cos2','swing_hip_sin2']
def old(c):return np.r_[locked(c),np.zeros(7)]
MASSES=['rep','min','max']
@functools.lru_cache(2)
def engine(code,n):
    pkg=MOTORS[code]
    eng.envelope=lambda _:mod.envelope(pkg)
    models=[]
    for mu in [1.,.65,.45]:
        for mass in MASSES:
            m=x.make(pkg,mass,'nominal')
            if mu!=1:
                m=copy.copy(m)
                for g in ['floor','l_sole','r_sole']:m.geom(g).friction[0]=mu
            models.append(m)
    return eng.Engine('K210',models,[0]*n,threads=min(n,10))
# mu index, supply V, delay in servo ticks, observation lag in policy ticks, lateral pulse N
cases={'normal':(0,11.024,0,0,0),'lowV':(0,10.5,0,0,0),'grip':(1,11.024,0,0,0),'slip':(2,11.024,0,0,0),
       'lag4':(0,11.024,2,0,0),'lag8':(0,11.024,4,0,0),'lag28':(0,11.024,4,1,0),
       'mix':(1,10.5,2,0,0),'push':(0,11.024,0,0,4),'push2':(0,11.024,0,0,2),
       'long':(0,11.024,0,0,0),'cycle':(0,11.024,0,0,0),'mild':(1,10.8,1,0,0)}
def sim(code,pars,conditions,seconds,save=None,trace=False,loc=None):
    scenario=[k[3] for k in conditions]
    conditions=[k[:3] for k in conditions]
    mu,voltage,delay,lag,push=np.array([cases[a] for a in scenario]).T
    cycles=np.array([a=='cycle' for a in scenario])
    n=len(pars)
    p=np.array(pars)
    e=engine(code,n)
    sel=np.array([m for m,s,l in conditions])+3*mu.astype(int)
    lead=np.array([l for m,s,l in conditions])
    jitter=np.deg2rad([np.random.default_rng(s).uniform(-.65,.65,13) for m,s,l in conditions])
    e.reset(np.arange(n),sel,jitter)
    e.par[:,6]=delay;e.par[:,8]=voltage/11.024
    e.par[:,0:2]=p[:,3:5]
    kg=np.array([e.models[i].body_mass.sum() for i in sel])
    pred=ro.actor(x.label)
    steps=int(seconds*50)
    hist=np.zeros((steps,n,113),np.float32)
    pose=np.zeros((steps,n,10),np.float32)
    start_x=e.f[:,82].copy()
    xy=np.zeros(n);prev=None
    if loc is not None:
        loc=np.array(loc)
        remembered=start_x.copy();delivered=remembered.copy()
        noise=np.array([np.random.default_rng(700000+s).normal(0,.010,steps//5+1) for m,s,l in conditions])
    if save:movie=[]
    if trace:
        accum=np.zeros((n,13,6));bounds=np.zeros(n);amps=np.zeros((n,4));torque_err=np.zeros(n)
        packs=mod.motors(MOTORS[code])
        imax=np.array([mod.SPEC[k][2] for k in packs])
        stall=np.array([mod.SPEC[k][1] for k in packs])
        idle=np.array([{'XL':.15,'XC':.06,'M210':.08,'M350':.08}[k] for k in packs])
    last=np.zeros((n,13))
    phase=(np.stack([lead,lead+1],1)*np.pi+np.pi)%(2*np.pi)-np.pi
    air=np.zeros((n,2))
    initial=e.read()
    ref=initial.yaw.copy()
    smooth=np.zeros(n)
    length=np.full(n,steps)
    alive=np.ones(n,bool)
    r=initial
    for step in range(steps):
        u=min(1.,step*.02/.9)
        ramp=u*u*(3-2*u)
        if cycles.any():
            v=(step%500)*.02 if p.shape[1]>33 else step*.02
            q=np.clip((v-6)/.9,0,1)-np.clip((v-10)/.9,0,1)
            if p.shape[1]>30:
                q=np.clip((v-6-p[:,30])/p[:,31],0,1)-np.clip((v-10)/.9,0,1)
                if p.shape[1]>33 and step>=500:q+=1-np.clip(v/.9,0,1)
                if step==500 or (p.shape[1]>33 and step%500==0 and (step>0 or p.shape[1]==34)):
                    phase=(np.stack([lead,lead+1],1)*np.pi+p[:,32,None]+np.pi)%(2*np.pi)-np.pi
            ramp=np.where(cycles,ramp*(1-q*q*(3-2*q)),ramp)
        else:ramp=np.full(n,ramp)
        e.par[:,9]=push*np.where(lead==0,1,-1) if 225<=step<230 else 0.
        sense=[r.yaw.copy(),r.gyro.copy(),r.gravity.copy(),r.joint_pos.copy(),r.joint_vel.copy(),e.f[:,82].copy()]
        if prev is None:prev=sense
        yaw,gyro,gravity,pos,vel,xx=[np.where(lag.reshape(n,*([1]*(u.ndim-1))),z,u) for z,u in zip(prev,sense)]
        prev=sense
        if loc is not None:
            if step%5==0:
                delivered=remembered
                remembered=xx.copy()+noise[:,step//5]
            xx=np.where(loc=='slow',delivered,np.where(loc=='off',start_x,xx))
        xy=.92*xy+.08*(xx-start_x)
        diff=yaw-ref
        smooth=.9*smooth+.1*np.arctan2(np.sin(diff),np.cos(diff))
        target=p[:,0]*ramp
        if p.shape[1]>29:
            ts=v if p.shape[1]>33 else np.where(cycles & (step>=500),step*.02-10,step*.02)
            a=np.clip((ts-1.1)/1.3,0,1)
            target*=1-p[:,29]*(1-a*a*(3-2*a))
        cmd=np.stack([target,np.zeros(n),np.clip(-p[:,2]*smooth-p[:,22]*xy,-.32,.32)*np.where(cycles,ramp,1)],1)
        obs=np.concatenate([gyro,gravity,cmd,pos-e.home,vel,last,eng.clock(np.where((np.linalg.norm(cmd,axis=1)>=.05)[:,None],phase,np.pi))],axis=1)
        last=pred(np.nan_to_num(obs).clip(-100,100))
        cs=np.cos(phase);sn=np.sin(phase)
        action=last.copy()
        for j,k in [(2,5),(3,8),(4,11),(5,14)]:
            idx=[j,j+6]
            adj=p[:,k,None]+p[:,k+1,None]*cs+p[:,k+2,None]*sn
            if j==2:adj+=p[:,21,None]*gyro[:,0,None]*np.array([1,-1])
            if j==3:adj+=-p[:,19,None]*vel[:,idx]+p[:,27,None]*np.cos(2*phase)+p[:,28,None]*np.sin(2*phase)
            if j==4:adj+=p[:,17,None]*np.cos(2*phase)+p[:,25,None]*np.sin(2*phase)
            if j==5:adj+=p[:,18,None]*np.sin(2*phase)-p[:,20,None]*vel[:,idx]+p[:,26,None]*np.cos(2*phase)
            action[:,idx]+=ramp[:,None]*adj
            if j in (3,5):
                action[:,idx]-=ramp[:,None]*p[:,23 if j==3 else 24,None]*(action[:,idx]+e.home[idx]-pos[:,idx])
        h=e.advance(action,trace)
        if trace:
            t=e.unpack(h)
            raw=t['raw'];a=t['applied'];dv=t['dq']
            torque_err=np.maximum(torque_err,t['transmission_error'].max((1,2)))
            bounds=np.maximum(bounds,np.degrees(np.maximum(e.lim[:,0]-t['q'],t['q']-e.lim[:,1]).max((1,2))))
            if step>=150:
                for ii,item in enumerate([raw**2,a**2,dv**2,(t['target']-t['q'])**2,abs(raw-a)>1e-5,abs(raw-a)]):
                    accum[:,:,ii]+=item.mean(1)
            rail=(np.maximum(a*dv,0)/.65+(a*imax/stall)**2*11.1/imax)/voltage[:,None,None]+idle
            amps[:,0]+=rail.sum(2).mean(1)
            amps[:,1]=np.maximum(amps[:,1],rail.sum(2).max(1))
            amps[:,2]=np.maximum(amps[:,2],np.maximum(rail[:,:,1:7].sum(2),rail[:,:,7:].sum(2)).max(1))
            amps[:,3]+=((a*imax/stall)**2).sum(2).mean(1)
        r=e.read()
        hist[step]=e.f
        if save:movie.append(e.states[:,1:1+e.m.nq].copy())
        pose[step,:,0]=np.degrees(np.arccos(np.clip(-r.gravity[:,2],-1,1)))
        pose[step,:,1]=np.degrees(np.maximum(np.maximum(e.lim[:,0]-r.joint_pos,r.joint_pos-e.lim[:,1]),0).max(1))
        pose[step,:,2:4]=r.foot_vel[:,:,2]
        pose[step,:,4:6]=r.foot_pos[:,:,0]
        pose[step,:,6:8]=phase
        pose[step,:,8:10]=r.foot_pos[:,:,1]
        fail=ro.fallen(e,r)
        length[alive&fail]=step+1
        alive&=~fail
        if not alive.any():break
        if fail.any():e.reset(np.flatnonzero(fail),e.select[fail])
        phase=(phase+2*np.pi*.02*p[:,1,None]+np.pi)%(2*np.pi)-np.pi
        air=(air+.02)*~r.contact
    output=[]
    for i,(mass,seed,lead) in enumerate(conditions):
        ns=length[i]
        f=hist[:ns,i];k=pose[:ns,i]
        start=150 if ns>155 else 0
        com=f[:,82:85]
        gr=f[:,93:113].reshape(-1,2)/(kg[i]*9.81)
        contact=gr>=.05
        initial_imp=[];all_imp=[];impacts=[];down=[];stride=[]
        for side in [0,1]:
            ev=[(a,b) for a,b in met.events(contact[:,side]) if a>0]
            for a,b in ev:
                peak=gr[a:min(a+15,b),side].max()
                all_imp.append(peak)
                if a<1500:initial_imp.append(peak);continue
                if cycles[i] and not (a<3000 or a>=6500):continue
                impacts.append(peak)
                down.append(-k[max(0,a//10-2),2+side])
            stride.extend([k[(a+b)//20,8+side]-k[(c+d)//20,8+side] for (a,b),(c,d) in zip(ev,ev[1:])])
        impact=np.percentile(impacts,95) if impacts else np.nan
        speed=-(com[-1,1]-com[start,1])/max(.02,.02*(ns-start-1))
        if cycles[i] and ns>655:speed=-(com[299,1]-com[150,1]+com[-1,1]-com[650,1])/(.02*(149+ns-651))
        sat=100*f[start:,13:26].mean(0)
        gap=f[:,80].min()*1000
        hit=f[:,81].max()
        rom=k[:,1].max()
        tilt=np.sqrt(np.mean(k[start:,0]**2))
        lateral=abs(com[-1,0]-com[0,0])
        row=dict(code=code,mass=['rep','min','max'][mass],seed=seed,lead=lead,duration=ns*.02,
            complete=int(alive[i]),speed=float(speed) if ns>155 else np.nan,impact=impact,landings=len(impacts),
            gap_mm=gap,hit_N=hit,rom_deg=rom,tilt_deg=tilt,lat_m=lateral,hp=max(sat[3],sat[9]),knee=max(sat[4],sat[10]),
            ap=max(sat[5],sat[11]),hr=max(sat[2],sat[8]),max_sat=max(sat),down_ms=np.mean(down) if down else np.nan,
            stride_m=np.median(stride) if stride else np.nan,com_z_mm=1000*np.ptp(com[start:,2]),
            com_x_mm=1000*np.std(com[start:,0]-np.linspace(com[start,0],com[-1,0],ns-start)),
            work_W=f[:,26:39].sum()/(ns*.02),kg=kg[i])
        row.update(scenario=scenario[i],V=voltage[i],mu=[1,.65,.45][int(mu[i])],delay_ms=int(2*delay[i]+lag[i]*20),
            start_peak=max(initial_imp,default=np.nan),whole_p95=np.percentile(all_imp,95) if all_imp else np.nan,
            peak=max(all_imp,default=np.nan),lat_max=np.max(abs(com[:,0]-start_x[i])),tilt_max=k[:,0].max(),
            stop_drift=np.nan,stop_speed=np.nan,restart_speed=np.nan,slowest_3s=np.nan)
        if cycles[i] and ns>655:
            row.update(stop_drift=np.linalg.norm(com[499,:2]-com[400,:2]),stop_speed=np.linalg.norm(com[499,:2]-com[450,:2])/.98,restart_speed=-(com[-1,1]-com[650,1])/((ns-651)*.02))
        if ns>=301:row['slowest_3s']=np.min((com[150:-150,1]-com[300:,1])/3)
        if trace:
            row['rom_deg']=bounds[i] if alive[i] else max(rom,bounds[i])
            if alive[i]:
                z=accum[i]/(steps-150)
                row.update(amps=amps[i,0]/steps,peak_A=amps[i,1],leg_A=amps[i,2],heat=amps[i,3]/steps,power=amps[i,0]/steps*voltage[i],
                    rms_deg=np.degrees(np.sqrt(z[:,3])).mean(),transmission=torque_err[i])
                for name,idx in [('hip',3),('ankle',5)]:
                    v=z[[idx,idx+6]]
                    row[name+'_rms_deg']=np.degrees(np.sqrt(v[:,3])).mean()
                    row[name+'_req_Nm']=np.sqrt(v[:,0]).mean()
                    row[name+'_out_Nm']=np.sqrt(v[:,1]).mean()
                    row[name+'_short_Nm']=v[:,5].mean()
        if save and i in save:
            np.savez_compressed(E/(save[i]+'.npz'),qpos=np.array(movie)[:ns,i],com=com,grf=gr,gap=f[:,80],sat=f[:,13:26])
        row['geom']=int(gap>=-.05 and hit<=.1 and row['rom_deg']<=2)
        row['safety']=int(alive[i] and row['geom'] and impact<=1.8 and row['whole_p95']<=1.8 and len(impacts)>=seconds)
        row['route']=int(row['safety'] and row['lat_max']<=.10 and tilt<=12 and row['tilt_max']<=20)
        row['reserve']=int(row['max_sat']<=20)
        row['goal']=int(row['route'] and row['reserve'] and .39<=speed<=.41)
        output.append(row)
    return output
if __name__=='__main__':
    for c in 'AC':
        cond=[(0,241103,l,k) for k in ['normal','lag4','lag8','lag28','lowV','grip','push','mix','mild'] for l in range(2)]
        out=[]
        for gain in [0,1.3]:
            p=old(c);p[22]=gain
            rows=sim(c,[p]*len(cond),cond,8)
            for r in rows:r['gain']=gain
            out.extend(rows)
            print(c,gain,[(r['scenario'],r['duration'],round(r['speed'],3),round(r['impact'],2),round(r['lat_max'],3)) for r in rows[::2]])
        co.write(D/f'pilot_{c}.csv',out)

